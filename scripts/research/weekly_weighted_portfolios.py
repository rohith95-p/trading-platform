"""Native MT5 research portfolio with time-of-day return estimates and risk-adjusted voting."""
import json
import numpy as np
import pandas as pd
from scripts.research.second_portfolio import ARCHIVE
from scripts.research.path_hunt_100 import COMMON, OUTPUT
from scripts.research.path_hunt_native import run
from scripts.research.four_atlas_archive import load_bars
from scripts.research.ten_xau_setups import signals,simulate,within_period,portfolio_vector

def build(year):
    bars=load_bars(year)
    ref=within_period(signals(bars),year)
    sides=ref[["MACDZeroCross","HeikinAshiFlip","KaufmanAdaptive"]].copy()
    for name in ("CurvedRetracement","PlatinumResidual","SemivarianceRotation"):
        v=pd.read_csv(ARCHIVE/f"{name}_{year}_events.csv",index_col=0,parse_dates=True)
        sides[name]=v[name].reindex(ref.index,fill_value=0)
    for name in ("H039","H051","H076","JumpConfirm"):
        v=pd.read_csv(COMMON/f"Path{name}{year}.csv")
        sides[name]=pd.Series(v.retest.to_numpy(),index=pd.to_datetime(v.utc_block,unit="s",utc=True)).reindex(ref.index,fill_value=0)
    idx=pd.to_datetime(bars.m15["time"],unit="s",utc=True)
    prices=pd.Series(bars.m15["open"],index=idx)
    clock=idx.hour*60+idx.minute
    forward=(prices.shift(-4)/prices-1).where(idx.to_series().shift(-4)-idx==pd.Timedelta(hours=1))
    history=forward.groupby(clock).transform(lambda x:x.shift().rolling(30,min_periods=25).mean())
    noise=forward.groupby(clock).transform(lambda x:x.shift().rolling(30,min_periods=25).std())
    sides["ClockDrift"]=np.sign(history).where(history.abs()>.3*noise,0).reindex(ref.index)
    minute=ref.index.hour*60+ref.index.minute
    sides.loc[(minute<435)|(minute>990)|(ref.index.weekday>=5)]=0
    votes=pd.DataFrame(index=sides.index)
    for name in sides:
        t=simulate(sides[[name]].assign(atr=ref.atr),name,year,lots=.01)
        net=pd.Series(t.net_pl.astype(float).to_numpy(),index=pd.to_datetime(t.exit_time_ms,unit="ms",utc=True))
        window=net.rolling(40,min_periods=15)
        score=window.mean()/window.std().replace(0,np.nan)
        prior=score.reindex(ref.index-pd.Timedelta(milliseconds=1),method="ffill").to_numpy()
        votes[name]=sides[name]*np.clip(prior,0,1)
    for key,threshold in (("WeeklyWeighted",.15),("WeeklyStrong",.35)):
        total=votes.sum(axis=1)
        side=np.sign(total).where(total.abs()>=threshold,0)
        for suffix in ("","F"):
            portfolio_vector(pd.DataFrame({key:side,"atr":ref.atr}),key,COMMON/f"Path{key}{year}{suffix}.csv",funded=bool(suffix))

if __name__=="__main__":
    results={}
    for year in (2026,2025,2024):
        build(year)
        for key in ("WeeklyWeighted","WeeklyStrong"):
            outcome=run(key,year)
            results.setdefault(key,{})[year]=outcome
            (OUTPUT/"weekly_weighted_portfolios.json").write_text(json.dumps(results,indent=2))
            funded=outcome["funded"]
            print(key,year,outcome["evaluation"]["atlas"]["status"],(funded["atlas"]["status"],funded["atlas"]["modeled_cash_received"]) if funded else None,flush=True)
