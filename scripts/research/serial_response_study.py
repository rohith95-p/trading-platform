"""Screen three causal intraday hypotheses in 2024, then run the selected signal in MT5."""
import json
import numpy as np
import pandas as pd
from scripts.research.four_atlas_archive import load_bars
from scripts.research.path_hunt_100 import COMMON, OUTPUT
from scripts.research.path_hunt_native import native
from scripts.research.ten_xau_setups import portfolio_vector, year_dates
from scripts.research.two_hundred_cash import TwoHundred, replay


def candidates(year):
    b = pd.DataFrame(load_bars(year).m15)
    b.index = pd.DatetimeIndex(pd.to_datetime(b.time,unit="s",utc=True))
    r = b.close.diff()
    atr = (b.high-b.low).rolling(16).mean()
    corr = r.shift(1).rolling(32).corr(r.shift(2))
    move = r.abs() > .5*atr
    # Fade isolated shocks when recent returns alternate, follow them when serially persistent.
    serial = (np.sign(r)*np.sign(corr)).where(move & (corr.abs()>.20),0)
    # Two consecutive rising lows versus falling highs while candle ranges contract.
    inside = (b.high-b.low) < .7*atr
    squeeze = (b.low.diff().gt(0)&b.low.diff().shift().gt(0)&r.gt(0)).astype(int) - (b.high.diff().lt(0)&b.high.diff().shift().lt(0)&r.lt(0)).astype(int)
    # Catch an intraday reversal when two successive directional impulses have opposite signs
    # and the smaller impulse consumed more quote updates per dollar of movement.
    travel = r.rolling(3).sum()
    updates = b.tick_volume.rolling(3).sum()
    old = travel.shift(3)
    turn = np.sign(old).where((old*travel<0)&(old.abs()>atr)&(travel.abs()<.6*old.abs())&(updates>1.3*updates.shift(3)),0)
    signals = pd.DataFrame(dict(SerialResponse=serial,ContractingSteps=squeeze.where(inside,0),InefficientCountermove=turn),index=b.index).shift().fillna(0)
    valid = (b.time.diff(35)==35*900)&(b.index.year==year)&(b.index.hour>=8)&(b.index.hour<16)
    return b,signals.where(valid,0,axis=0).astype(int)


def screen():
    b,s=candidates(2024)
    result={}
    for name,side in s.items():
        ix=side[side.ne(0)].groupby(side[side.ne(0)].index.date).head(1).index
        # Fixed one-hour closeout, with both sides of the observed spread and a slippage allowance.
        future=b.open.shift(-4)
        pnl=(side*(future-b.open)-np.where(side.gt(0),b.spread,b.spread.shift(-4))*.001-.10).where(b.time.shift(-4)-b.time==3600).loc[ix].dropna()
        monthly=pnl.resample("MS").sum()
        result[name]=dict(trades=len(pnl),net=float(pnl.sum()),positive_months=int((monthly>0).sum()),months=len(monthly),median=float(monthly.median()))
    return result


if __name__=="__main__":
    archive=OUTPUT/"serial_response_study.json"
    scores=screen()
    best=max(scores,key=lambda k:(scores[k]["positive_months"],scores[k]["median"]))
    results=dict(screen_2024=scores,selected=best,runs={})
    archive.write_text(json.dumps(results,indent=2))
    for year in (2025,2026):
        bars,s=candidates(year)
        for mixed in (False,True):
            key="New"+best+("Mixed" if mixed else "Solo")
            for suffix in ("","F"):
                path=COMMON/f"Path{key}{year}{suffix}.csv"
                portfolio_vector(s[[best]].assign(atr=1.),best,path,funded=bool(suffix))
                if mixed:
                    extra=pd.read_csv(path).set_index("utc_block")
                    core=pd.read_csv(COMMON/f"PathMixedAdaptive{year}{suffix}.csv").set_index("utc_block")
                    combined=core.reindex(core.index.union(extra.index)).fillna(0).astype(int)
                    free=combined[["retained_magic","retest","failed_break"]].eq(0).all(axis=1)
                    combined.loc[free,"retest"]=extra.retest.reindex(combined.index[free],fill_value=0)
                    combined.sort_index().to_csv(path,lineterminator="\n")
            start,end=year_dates(year)
            ev=native(key,year,"evaluation",start,shared=mixed)
            funded=None
            if ev["next_funded_start"] and ev["next_funded_start"]<end:
                native(key,year,"funded",ev["next_funded_start"],shared=mixed)
                funded=replay(year,key,TwoHundred)
            results["runs"][f"{year}_{key}"]=dict(evaluation=ev["atlas"]["status"],funded=funded)
            archive.write_text(json.dumps(results,indent=2))
            print(year,key,ev["atlas"]["status"],funded and funded["payout_months"],flush=True)
