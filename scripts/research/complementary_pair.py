"""Choose complementary signal pairs on 2024 only and verify their frozen union in MT5."""
from itertools import combinations
import json
import pandas as pd
from scripts.research.second_portfolio import ARCHIVE
from scripts.research.ten_xau_setups import simulate,portfolio_vector
from scripts.research.path_hunt_100 import COMMON,OUTPUT
from scripts.research.path_hunt_native import native
from scripts.research.two_hundred_cash import replay,TwoHundred
from research.mt5_small_cash.atlas_comparison import StandardAccess

def read(name,year):
    return pd.read_csv(ARCHIVE/f"{name}_{year}_events.csv",index_col=0,parse_dates=True)

def frame(pair,year):
    a,b=pair
    x=read(a,year)
    s=x[a].add(read(b,year)[b],fill_value=0).clip(-1,1)
    return pd.DataFrame({"pair":s,"atr":x.atr}).dropna()

def select():
    names=sorted(p.name.split("_2024")[0] for p in ARCHIVE.glob("*_2024_events.csv"))
    months=pd.period_range("2024-01","2024-12",freq="M").astype(str)
    pnl={}
    for name in names:
        trades=simulate(read(name,2024),name,2024,lots=.01)
        if len(trades)<12:continue
        month=pd.to_datetime(trades.exit_time_ms,unit="ms",utc=True).dt.strftime("%Y-%m")
        pnl[name]=trades.net_pl.groupby(month).sum().reindex(months,fill_value=0)
    ranked=[]
    for a,b in combinations(pnl,2):
        sums=pnl[a]+pnl[b]
        if min(pnl[a].sum(),pnl[b].sum())<=0:continue
        ranked.append((float(sums.quantile(.25)),float(sums.median()),a,b))
    return sorted(ranked,reverse=True)

if __name__=="__main__":
    ranked=select()
    out=dict(training_year=2024,positive_pairs=len(ranked),screen=ranked[:5],runs={})
    dest=OUTPUT/"complementary_pair.json"
    dest.write_text(json.dumps(out,indent=2))
    if ranked:
        pair=ranked[0][2:]
        for y in (2025,2026):
            key="LowerQuartilePairJan"
            path=COMMON/f"Path{key}{y}F.csv"
            portfolio_vector(frame(pair,y),"pair",path,funded=True)
            extra=pd.read_csv(path).set_index("utc_block")
            core=pd.read_csv(COMMON/f"PathMixedAdaptive{y}F.csv").set_index("utc_block")
            merged=core.reindex(core.index.union(extra.index)).fillna(0).astype(int)
            free=merged[["retest","failed_break","retained_magic"]].eq(0).all(axis=1)
            merged.loc[free,"retest"]=extra.retest.reindex(merged.index[free],fill_value=0)
            merged.sort_index().to_csv(path,lineterminator="\n")
            native(key,y,"funded",f"{y}-01-01",shared=True)
            out["runs"][y]={str(c):replay(y,key,cls) for c,cls in ((100,StandardAccess),(200,TwoHundred))}
            dest.write_text(json.dumps(out,indent=2))
            print(y,pair,out["runs"][y]["200"]["payout_months"],flush=True)
