"""Measure monthly buyer coverage from January on an already-funded account."""
import json
from shutil import copyfile
from scripts.research.path_hunt_native import native
from scripts.research.path_hunt_100 import COMMON,OUTPUT
from scripts.research.two_hundred_cash import TwoHundred,replay
from research.mt5_small_cash.atlas_comparison import StandardAccess

if __name__=="__main__":
    study=json.loads((OUTPUT/"serial_response_study.json").read_text())
    results={}
    for y in (2025,2026):
        for base in ("MixedAdaptive","New"+study["selected"]+"Mixed"):
            key=base+"JanFunded"
            copyfile(COMMON/f"Path{base}{y}F.csv",COMMON/f"Path{key}{y}F.csv")
            native(key,y,"funded",f"{y}-01-01",shared=True)
            for account,cash in ((StandardAccess,100),(TwoHundred,200)):
                r=replay(y,key,account)
                monthly={}
                for receipt in r["payouts"]:
                    month=receipt["time"][:7]
                    monthly[month]=monthly.get(month,0)+receipt["modeled_cash"]
                results[f"{y}_{base}_{cash}"]=dict(status=r["status"],cash_by_month=monthly,
                    qualified_months=sum(v>=200 for v in monthly.values()),months=r["months_observed"],dd=r["dd"])
                (OUTPUT/"january_monthly_coverage.json").write_text(json.dumps(results,indent=2))
                print(y,base,cash,r["status"],monthly,flush=True)
