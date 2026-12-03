"""Screen frozen entry vectors using executable quotes before native confirmation."""
import json
from pathlib import Path
import pandas as pd
from scripts.research.path_hunt_100 import OUTPUT, COMMON
from scripts.research.four_atlas_archive import load_bars
from scripts.research.ten_xau_setups import simulate
from src.research.market_study import atr


def screen():
    result={}
    for year in (2026,2025,2024):
        bars=load_bars(year).m15
        times=pd.to_datetime(bars["time"],unit="s",utc=True)
        volatility=pd.Series(atr(bars,14),index=times).shift()
        for key in pd.read_csv(OUTPUT/f"inventory{year}.csv").id:
            vectors=pd.read_csv(COMMON/f"Path{key}{year}.csv")
            index=pd.to_datetime(vectors.utc_block,unit="s",utc=True)
            frame=pd.DataFrame({key:vectors.retest.to_numpy(),"atr":volatility.reindex(index).to_numpy()},index=index)
            trades=simulate(frame,key,year,adaptive=True)
            pnl=trades.net_pl.astype(float)
            loss=-pnl[pnl<0].sum()
            pf=float(pnl[pnl>0].sum()/loss) if loss else None
            net=float(pnl.sum())
            passed=bool(len(pnl)>=20 and pf is not None and pf>=1.3 and net-pnl.max()>0 and net-len(pnl)>0)
            result.setdefault(key,{})[str(year)]=dict(trades=len(pnl),net=net,pf=pf,passed=passed)
        (OUTPUT/"screen.json").write_text(json.dumps(result,indent=2))
        print(year,[k for k,v in result.items() if v[str(year)]["passed"]],flush=True)

if __name__=="__main__":
    screen()
