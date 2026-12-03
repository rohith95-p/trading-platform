"""Test a causal switch between retained and research setups using closed shadow trades."""
import json
import pandas as pd
from research.mt5_small_cash.atlas_comparison import StandardAccess, replay
from scripts.research.two_hundred_cash import TwoHundred
from scripts.research.path_hunt_native import native
from scripts.research.path_hunt_100 import OUTPUT, COMMON
from scripts.research.retained_native_account import comparable, normalize, read_export


def build(year,key):
    shadow=OUTPUT/"native"/f"RetainedStructureResearch_{year}_portfolio_funded_combined_mask5_phase_split_MixedAdaptiveJanFunded_deals.csv"
    trades=comparable(normalize(read_export(shadow))).sort_values("exit_time_ms")
    frame=pd.read_csv(COMMON/f"PathMixedAdaptive{year}F.csv").set_index("utc_block")
    research=trades.strategy.astype(str).str.startswith("STRUCTURE_")
    if research.all() or not research.any():
        raise ValueError("Expected two distinct strategy sleeves")
    for selector,columns in [(research,["retest","failed_break"]),(~research,["keep"])]:
        sleeve=trades.loc[selector]
        # Until twelve shadow closes, retain the benchmark decision. Afterwards allow
        # entries only while the sleeve's last twelve exits have positive total net P&L.
        score=pd.Series(sleeve.net_pl.rolling(12).sum().to_numpy(),index=sleeve.exit_time_ms)
        score=score.groupby(level=0).last()
        prior=score.reindex(frame.index*1000-1,method="ffill")
        frame.loc[prior.lt(0).to_numpy(),columns]=0
    frame.to_csv(COMMON/f"Path{key}{year}F.csv",lineterminator="\n")
    monthly=trades.assign(month=pd.to_datetime(trades.exit_time_ms,unit="ms",utc=True).dt.strftime("%Y-%m")).groupby("month").net_pl.agg(["sum","size"])
    return dict(positive_months=int(monthly["sum"].gt(0).sum()),months_earning_222=int(monthly["sum"].ge(222.23).sum()),monthly_net={str(k):round(v,2) for k,v in monthly["sum"].items()})

if __name__=="__main__":
    rows={}
    key="ClosedSleeveSwitchJan"
    for year in (2025,2026):
        diag=build(year,key)
        native(key,year,"funded",f"{year}-01-01",shared=True)
        records={}
        for label,cls in [(100,StandardAccess),(200,TwoHundred)]:
            r=replay(year,key,cls)
            months={}
            for p in r["payouts"]:
                month=p["time"][:7]
                months[month]=months.get(month,0)+p["modeled_cash"]
            records[label]=dict(status=r["status"],net=r["net"],drawdown=r["dd"],monthly_cash=months,months_at_target=sum(x>=200 for x in months.values()))
        rows[year]=dict(baseline_diagnostic=diag,switched=records)
        (OUTPUT/"closed_sleeve_switch.json").write_text(json.dumps(rows,indent=2))
        print(year,records,flush=True)
