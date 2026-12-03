"""Frozen intraday return models: 2023 estimation, 2024 selection, 2025/26 native verification."""
import json
from itertools import product
import numpy as np
import pandas as pd
from scripts.research.four_atlas_archive import load_bars
from scripts.research.ten_xau_setups import simulate,portfolio_vector
from scripts.research.path_hunt_100 import COMMON,OUTPUT
from scripts.research.path_hunt_native import native
from scripts.research.two_hundred_cash import replay,TwoHundred
from research.mt5_small_cash.atlas_comparison import StandardAccess


def features(year):
    b=pd.DataFrame(load_bars(year).m15)
    b.index=pd.DatetimeIndex(pd.to_datetime(b.time,unit="s",utc=True))
    width=(b.high-b.low).rolling(16).mean().replace(0,np.nan)
    returns={str(n):b.close.diff(n)/width for n in (1,4,16,48)}
    tape=pd.DataFrame(returns,index=b.index)
    tape["location"]=(b.close-b.low)/(b.high-b.low).replace(0,np.nan)-.5
    tape["quote_change"]=np.log1p(b.tick_volume)-np.log1p(b.tick_volume.rolling(48).median())
    tape["range_change"]=np.log(width/width.rolling(48).mean())
    tape["spread_change"]=np.log((1+b.spread)/(1+b.spread.rolling(48).median()))
    tape=tape.clip(-6,6).shift(1)
    # All interactions are known at the new bar open.
    for n in returns:
        tape[n+"_volume"]=tape[n]*tape.quote_change
        tape[n+"_range"]=tape[n]*tape.range_change
    valid=(b.index.year==year)&(b.index.hour>=7)&(b.index.hour<17)&(b.time.diff(49)==49*900)
    valid &= tape.notna().all(axis=1)
    return b.loc[valid],tape.loc[valid],width.shift(1).loc[valid]


def model(years,horizon):
    b,x,atr=years[2023]
    # Use exact timestamp joins so overnight/weekend gaps never receive a short-horizon label.
    exit_price=b.open.reindex(b.index+pd.Timedelta(minutes=15*horizon)).to_numpy()
    y=(exit_price-b.open)/atr
    valid=y.notna()
    matrix=x.loc[valid].to_numpy()
    mean=matrix.mean(axis=0)
    scale=np.maximum(matrix.std(axis=0),1e-6)
    z=(matrix-mean)/scale
    coef=np.linalg.solve(z.T@z+np.eye(z.shape[1])*len(z)*.1,z.T@y.loc[valid].clip(-5,5))
    return {year:pd.Series(((xx.to_numpy()-mean)/scale)@coef,index=xx.index) for year,(_,xx,_) in years.items()}


def tape(pred,atr,cut,style):
    side=np.sign(pred).where(pred.abs()>=cut,0)
    if style=="open":side=side.where(side.index.hour<12,0)
    if style=="late":side=side.where(side.index.hour>=12,0)
    return pd.DataFrame({"forecast":side.astype(int),"atr":atr})


def run():
    years={y:features(y) for y in (2023,2024,2025,2026)}
    predictions={h:model(years,h) for h in (2,4,8)}
    scores=[]
    for h,q,session in product(predictions,(.8,.9,.97),("all","open","late")):
        cut=float(predictions[h][2023].abs().quantile(q))
        f=tape(predictions[h][2024],years[2024][2],cut,session)
        trades=simulate(f,"forecast",2024,lots=.01)
        if len(trades)<12:continue
        month=pd.to_datetime(trades.exit_time_ms,unit="ms",utc=True).dt.month
        totals=trades.net_pl.groupby(month).sum().reindex(range(1,13),fill_value=0)
        scores.append(dict(h=h,q=q,session=session,cut=cut,trades=len(trades),positive=int((totals>0).sum()),lower=float(totals.quantile(.25)),net=float(totals.sum())))
    scores.sort(key=lambda r:(r["lower"],r["positive"],r["net"]),reverse=True)
    out=dict(training=2023,selection=2024,variants=scores,runs={})
    dest=OUTPUT/"frozen_forecasts.json"
    dest.write_text(json.dumps(out,indent=2))
    # Test all distinct holding-horizon families whose selection-year net was positive.
    for h in predictions:
        r=next((v for v in scores if v["h"]==h and v["net"]>0),None)
        if r is None:continue
        for year in (2025,2026):
            key=f"FrozenForecastH{h}Jan"
            path=COMMON/f"Path{key}{year}F.csv"
            portfolio_vector(tape(predictions[h][year],years[year][2],r["cut"],r["session"]),"forecast",path,funded=True)
            extra=pd.read_csv(path).set_index("utc_block")
            base=pd.read_csv(COMMON/f"PathMixedAdaptive{year}F.csv").set_index("utc_block")
            merged=base.reindex(base.index.union(extra.index)).fillna(0).astype(int)
            free=merged[["retained_magic","retest","failed_break"]].eq(0).all(axis=1)
            merged.loc[free,"retest"]=extra.retest.reindex(merged.index[free],fill_value=0)
            merged.sort_index().to_csv(path,lineterminator="\n")
            native(key,year,"funded",f"{year}-01-01",shared=True)
            records={}
            for amount,cls in ((100,StandardAccess),(200,TwoHundred)):
                result=replay(year,key,cls)
                by_month={}
                for payout in result["payouts"]:
                    m=payout["time"][:7]
                    by_month[m]=by_month.get(m,0)+payout["modeled_cash"]
                records[amount]=dict(status=result["status"],net=result["net"],dd=result["dd"],cash=by_month,passed_months=sum(x>=200 for x in by_month.values()))
            out["runs"][f"{h}_{year}"]=records
            dest.write_text(json.dumps(out,indent=2))
            print(h,year,records,flush=True)
if __name__=="__main__":run()
