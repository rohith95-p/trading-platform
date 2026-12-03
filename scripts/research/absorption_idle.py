"""Add a closed-bar absorption signal on otherwise unused portfolio blocks."""
import json
from pathlib import Path
import pandas as pd

from scripts.research.four_atlas_archive import load_bars
from scripts.research.path_hunt_100 import COMMON, OUTPUT
from scripts.research.path_hunt_native import native
from scripts.research.ten_xau_setups import year_dates


def build(year):
    bars = pd.DataFrame(load_bars(year).m15)
    bars.index = pd.to_datetime(bars.time, unit="s", utc=True)
    span = (bars.high-bars.low).replace(0,float("nan"))
    location = (bars.close-bars.low)/span
    # Typical volume and range are compared with the same clock slot on prior days.
    clock = bars.index.hour*60+bars.index.minute
    def prior_median(series):
        return series.groupby(clock).transform(lambda group:group.shift().rolling(20,min_periods=15).median())
    active = bars.tick_volume >= 1.5*prior_median(bars.tick_volume)
    compressed = span <= prior_median(span)
    displacement = bars.close.diff(4)
    buy = active & compressed & (location>=.75) & (displacement<0)
    sell = active & compressed & (location<=.25) & (displacement>0)
    signal = buy.astype(int)-sell.astype(int)
    signal.index=(bars.time+900).to_numpy()
    eligible = ((signal.index%86400>=8*3600)&(signal.index%86400<16*3600)
                &(bars.time.diff(4).to_numpy()==3600))
    signal=signal[eligible & signal.ne(0)]
    start,end=year_dates(year)
    signal=signal[(signal.index>=pd.Timestamp(start,tz="UTC").timestamp())&(signal.index<pd.Timestamp(end,tz="UTC").timestamp())]
    for suffix in ("","F"):
        base=pd.read_csv(COMMON/f"PathMixedAdaptive{year}{suffix}.csv").set_index("utc_block")
        before=base.index
        base=base.reindex(before.union(signal.index)).fillna(0).astype(int)
        free=base[["retest","failed_break","retained_magic"]].eq(0).all(axis=1)
        base.loc[free,"failed_break"]=signal.reindex(base.index[free],fill_value=0)
        base.index.name="utc_block"
        base.sort_index().to_csv(COMMON/f"PathAbsorptionIdle{year}{suffix}.csv",lineterminator="\n")
    return len(signal)


if __name__=="__main__":
    results={}
    for year in (2025,2026):
        candidates=build(year)
        key="AbsorptionIdle"
        start,end=year_dates(year)
        ev=native(key,year,"evaluation",start,shared=True)
        funded=None
        if ev["next_funded_start"] and ev["next_funded_start"]<end:
            funded=native(key,year,"funded",ev["next_funded_start"],shared=True)
        results[year]=dict(signals=candidates,evaluation=ev,funded=funded)
        (OUTPUT/"absorption_idle.json").write_text(json.dumps(results,indent=2))
        print(year,candidates,ev["atlas"]["status"],funded and funded["atlas"]["modeled_cash_received"],flush=True)
