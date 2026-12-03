"""Test a spread-normalization reversal on otherwise unused mixed-portfolio blocks."""
import json
import numpy as np
import pandas as pd
from scripts.research.path_hunt_100 import COMMON, OUTPUT
from scripts.research.four_atlas_archive import load_bars
from scripts.research.path_hunt_native import native
from scripts.research.ten_xau_setups import year_dates

KEY="SpreadRecoveryIdle"

def build(year):
    m=pd.DataFrame(load_bars(year).m1)
    clock=pd.to_datetime(m.time,unit="s",utc=True)
    slot=clock.dt.hour*60+clock.dt.minute
    typical=m.spread.groupby(slot).transform(lambda group:group.shift().rolling(20,min_periods=15).median())
    ratio=m.spread/typical.replace(0,np.nan)
    change=m.close-m.open
    block=m.time//900*900
    first=slot%15<12
    impulse=change.where(first,0).groupby(block).sum()
    shock=change.where(first & (ratio>=1.5),0).groupby(block).sum()
    recovery=change.where(~first,0).groupby(block).sum()
    normalized=ratio.where(~first).groupby(block).max()<=1.1
    valid=(m.groupby(block).size()==15)&normalized&(shock*impulse>0)&(shock.abs()>=impulse.abs()*.6)
    valid &= (recovery*impulse<0)&(recovery.abs()>=impulse.abs()*.25)&(recovery.abs()<impulse.abs())
    side=-np.sign(impulse[valid]).astype(int)
    side.index+=900
    start,end=year_dates(year)
    side=side[(side.index>=pd.Timestamp(start,tz="UTC").timestamp()) & (side.index<pd.Timestamp(end,tz="UTC").timestamp()) & (side.index%86400>=8*3600) & (side.index%86400<16*3600)]
    for suffix in ("","F"):
        frame=pd.read_csv(COMMON/f"PathMixedAdaptive{year}{suffix}.csv").set_index("utc_block")
        frame=frame.reindex(frame.index.union(side.index)).fillna(0).astype(int)
        free=frame[["retained_magic","retest","failed_break"]].eq(0).all(axis=1)
        frame.loc[free,"failed_break"]=side.reindex(frame.index[free],fill_value=0)
        frame.index.name="utc_block"
        frame.sort_index().to_csv(COMMON/f"Path{KEY}{year}{suffix}.csv",lineterminator="\n")
    return len(side)

if __name__=="__main__":
    results={}
    for y in (2025,2026):
        count=build(y)
        start,end=year_dates(y)
        ev=native(KEY,y,"evaluation",start,shared=True)
        funded=None
        if ev["next_funded_start"] and ev["next_funded_start"]<end:
            funded=native(KEY,y,"funded",ev["next_funded_start"],shared=True)
        results[y]=dict(signals=count,evaluation=ev,funded=funded)
        (OUTPUT/"spread_recovery_idle.json").write_text(json.dumps(results,indent=2))
        print(y,count,ev["atlas"]["status"],funded and funded["atlas"]["modeled_cash_received"],flush=True)
