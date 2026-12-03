"""Reserve Portfolio 2 for afternoons without a morning Portfolio 1 signal."""
import json
import pandas as pd
from scripts.research.mixed_monthly import build
from scripts.research.path_hunt_100 import COMMON,OUTPUT
from scripts.research.path_hunt_native import native
from scripts.research.ten_xau_setups import year_dates

key="MixedIdleDay"
if __name__=="__main__":
    results={}
    for year in (2025,2026):
        build(year,key,True)
        for suffix in ("","F"):
            path=COMMON/f"Path{key}{year}{suffix}.csv"
            frame=pd.read_csv(path).sort_values("utc_block")
            seen=frame.retained_magic.ne(0).groupby(frame.utc_block//86400).cummax()
            frame.loc[seen,["retest","failed_break"]]=0
            frame.to_csv(path,index=False,lineterminator="\n")
        start,end=year_dates(year)
        ev=native(key,year,"evaluation",start,shared=True)
        activated=ev["next_funded_start"]
        funded=native(key,year,"funded",activated,shared=True) if activated and activated<end else None
        results[year]=dict(evaluation=ev,funded=funded)
        (OUTPUT/"mixed_idle_day.json").write_text(json.dumps(results,indent=2))
        print(year,ev['atlas']['status'],(funded['net'],funded['atlas']['status'],funded['atlas']['modeled_cash_received']) if funded else None,flush=True)
