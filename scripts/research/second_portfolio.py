"""Separate-account tests of three frozen ways to combine gold research entries."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.path_hunt_100 import COMMON
from scripts.research.path_hunt_native import run
from scripts.research.four_atlas_archive import load_bars
from scripts.research.ten_xau_setups import signals, simulate, year_dates, within_period, portfolio_vector

ARCHIVE=Path("research/results/december_edge_hunt_complete_2026-12-03")
OUTPUT=Path("research/results/second_portfolio_2026-12-03.json")


def eligible_sides(year):
    reference=within_period(signals(load_bars(year)),year)
    sides=reference[["MACDZeroCross","HeikinAshiFlip","KaufmanAdaptive"]].copy()
    for name in ("CurvedRetracement","PlatinumResidual","SemivarianceRotation"):
        source=pd.read_csv(ARCHIVE/f"{name}_{year}_events.csv",index_col=0,parse_dates=True)
        sides[name]=source[name].reindex(sides.index,fill_value=0)
    for name in ("H039","H051","H076","JumpConfirm"):
        source=pd.read_csv(COMMON/f"Path{name}{year}.csv")
        signal=pd.Series(source.retest.to_numpy(),index=pd.to_datetime(source.utc_block,unit="s",utc=True))
        sides[name]=signal.reindex(sides.index,fill_value=0)
    scores=pd.DataFrame(index=sides.index)
    for name in sides:
        trades=simulate(sides[[name]].assign(atr=reference.atr),name,year,lots=.01)
        prior=pd.Series(trades.net_pl.astype(float).to_numpy(),index=pd.to_datetime(trades.exit_time_ms,unit="ms",utc=True))
        scores[name]=prior.rolling(30,min_periods=15).mean().reindex(sides.index-pd.Timedelta(milliseconds=1),method="ffill").to_numpy()
    eligible=sides.where(scores.gt(0),0)
    return reference,sides,eligible

def books(year):
    reference,sides,eligible=eligible_sides(year)
    for name,frame,minimum in (("SecondAny",sides,1),("SecondAgree",sides,2),("SecondAdaptive",eligible,1)):
        count=frame.ne(0).sum(axis=1)
        votes=frame.sum(axis=1)
        direction=np.sign(votes).where((count>=minimum)&(votes.abs()==count),0)
        vector=pd.DataFrame({name:direction,"atr":reference.atr})
        for suffix in ("","F"):
            portfolio_vector(vector,name,COMMON/f"Path{name}{year}{suffix}.csv",funded=bool(suffix))


if __name__=="__main__":
    results={}
    for year in (2026,2025,2024):
        books(year)
        for name in ("SecondAny","SecondAgree","SecondAdaptive"):
            record=run(name,year)
            results.setdefault(name,{})[year]=record
            OUTPUT.write_text(json.dumps(results,indent=2))
            ev=record["evaluation"]["atlas"]
            funded=record["funded"]
            print(name,year,ev["status"],None if funded is None else (funded["net"],funded["atlas"]["status"],funded["atlas"]["modeled_cash_received"]),flush=True)

