"""Closed-minute XAUUSD research candidates for independent native MT5 runs."""
import os
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.four_atlas_archive import load_bars
from scripts.research.ten_xau_setups import portfolio_vector, year_dates

OUTPUT = Path("research/results/path_hunt_100")
COMMON = Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files"


def generate(year):
    data = pd.DataFrame(load_bars(year).m1)
    index = pd.DatetimeIndex(pd.to_datetime(data.time, unit="s", utc=True))
    block = index.floor("15min")
    slot = index.minute % 15
    close = data.pivot_table(index=block, columns=slot, values="close", aggfunc="first")
    close = close.dropna()
    step = close.diff(axis=1).iloc[:, 1:]
    width = close.max(axis=1)-close.min(axis=1)
    path = step.abs().sum(axis=1).replace(0,np.nan)
    mean = close.mean(axis=1)
    early,late = step.iloc[:,:7],step.iloc[:,7:]
    volume = data.pivot_table(index=block,columns=slot,values="tick_volume",aggfunc="first").reindex(close.index)
    features = {
        "time_weighted_price_pressure": (mean-close.median(axis=1))/path,
        "return_tail_asymmetry": (step.quantile(.9,axis=1)+step.quantile(.1,axis=1))/path,
        "return_size_rank": step.mul(step.abs().rank(axis=1)).sum(axis=1)/path,
        "extreme_recency": (close.idxmax(axis=1)-close.idxmin(axis=1))/14,
        "volume_price_covariance": volume.corrwith(close,axis=1),
        "volume_weighted_displacement": ((close.mul(volume).sum(axis=1)/volume.sum(axis=1))-mean)/path,
        "up_down_duration": (step.gt(0).mul(np.arange(1,15)).sum(axis=1)-step.lt(0).mul(np.arange(1,15)).sum(axis=1))/105,
        "second_half_impact": late.sum(axis=1)/late.abs().sum(axis=1)-early.sum(axis=1)/early.abs().sum(axis=1),
        "outer_quartile_occupancy": (close.gt(close.min(axis=1)+width*.75,axis=0).sum(axis=1)-close.lt(close.min(axis=1)+width*.25,axis=0).sum(axis=1))/15,
        "post_jump_absorption": -(step.mul(step.abs().eq(step.abs().max(axis=1),axis=0)).sum(axis=1))/path,
    }
    contexts = {"range":width,"path_efficiency":width/path,"quote_activity":volume.sum(axis=1),
                "return_dispersion":step.std(axis=1),"volume_concentration":volume.max(axis=1)/volume.sum(axis=1)}
    regimes = {}
    for key,series in contexts.items():
        prior=series.shift(1).rolling(96,min_periods=96)
        regimes[key+"_low"]=series.lt(prior.quantile(.3))
        regimes[key+"_high"]=series.gt(prior.quantile(.7))
    start,end=year_dates(year)
    roster=[]
    for name,values in features.items():
        prior=values.shift().rolling(96,min_periods=96)
        side=values.gt(prior.quantile(.9)).astype(int)-values.lt(prior.quantile(.1)).astype(int)
        for regime,allowed in regimes.items():
            key=f"H{len(roster)+1:03d}"
            signal=side.where(allowed,0)
            signal.index=signal.index+pd.Timedelta(minutes=15)
            signal=signal.loc[(signal.index>=pd.Timestamp(start,tz="UTC")) & (signal.index<pd.Timestamp(end,tz="UTC"))]
            minute=signal.index.hour*60+signal.index.minute
            signal=signal[(signal.index.weekday<5)&(minute>=435)&(minute<=990)]
            frame=pd.DataFrame({key:signal,"atr":1.0})
            portfolio_vector(frame,key,COMMON/f"Path{key}{year}.csv")
            portfolio_vector(frame,key,COMMON/f"Path{key}{year}F.csv",funded=True)
            roster.append((key,name,regime,int(signal.ne(0).sum())))
    pd.DataFrame(roster,columns=["id","signal","context","signals"]).to_csv(OUTPUT/f"inventory{year}.csv",index=False)


if __name__=="__main__":
    OUTPUT.mkdir(parents=True,exist_ok=True)
    for period in (2026,2025,2024):
        generate(period)

