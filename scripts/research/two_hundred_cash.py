import json
from research.mt5_small_cash.atlas_comparison import StandardAccess, replay
from scripts.research.path_hunt_100 import OUTPUT
class TwoHundred(StandardAccess):
    payout_cash=200.
    gross_for_standard_payout=222.23

if __name__=="__main__":
    rows={}
    for year in (2025,2026):
        prefix=f"RetainedStructureResearch_{year}_portfolio_funded_combined_mask5_phase_split_"
        for file in sorted((OUTPUT/"native").glob(prefix+"*.json")):
            name=file.stem[len(prefix):]
            rows[f"{year}_{name}"]=replay(year,name,TwoHundred)
    (OUTPUT/"two_hundred_cash.json").write_text(json.dumps(rows,indent=2))
    for k,v in rows.items():
        print(k,len(v["payout_months"]),v["months_observed"],v["status"],round(v["net"],2))
