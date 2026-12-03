"""Compare native funded trade ledgers under the ordinary 28/14-day Access schedule."""
import json

import pandas as pd
from scripts.research.four_atlas_lifecycle import Account, audit_trade_ledger
from scripts.research.path_hunt_100 import OUTPUT
from scripts.research.retained_native_account import comparable, normalize, read_export

class StandardAccess(Account):
    gross_for_standard_payout = 111.12


def replay(year, name, account_type=StandardAccess):
    stem = OUTPUT/"native"/f"RetainedStructureResearch_{year}_portfolio_funded_combined_mask5_phase_split_{name}"
    record = json.loads(stem.with_suffix(".json").read_text())
    trades = comparable(normalize(read_export(stem.with_name(stem.name+"_deals.csv"))))
    start, end = pd.Timestamp(record["start"]), pd.Timestamp(record["end_exclusive"])
    cfg = dict(name=name,phase="funded",start=int(start.timestamp()),end_exclusive=int(end.timestamp()),net=float(trades.net_pl.sum()))
    account = audit_trade_ledger(cfg,trades,account_type=account_type)["atlas"]
    dates = pd.to_datetime(trades.entry_time_ms, unit="ms",utc=True).sort_values()
    full = pd.concat([pd.Series([start]), dates, pd.Series([end])],ignore_index=True)
    months = pd.period_range(start.strftime("%Y-%m"),(end-pd.Timedelta(seconds=1)).strftime("%Y-%m"),freq="M")
    return dict(start=record["start"],end=record["end_exclusive"],status=account["status"],payouts=account["modeled_payouts"],
                net=record["net"],pf=record["pf"],dd=account["max_equity_drawdown_pct"],fees_included=False,
                max_calendar_gap_days=round(full.diff().max().total_seconds()/86400,2),months_observed=len(months),
                payout_months=sorted({p["time"][:7] for p in account["modeled_payouts"]}))


if __name__=="__main__":
    data={}
    for year in (2025,2026):
        for name in ("MixedAdaptive","AbsorptionIdle","SpreadRecoveryIdle"):
            source=OUTPUT/"native"/f"RetainedStructureResearch_{year}_portfolio_funded_combined_mask5_phase_split_{name}.json"
            if source.exists():
                data[f"{year}_{name}"]=replay(year,name)
    (OUTPUT/"small_cash_followup_standard_atlas.json").write_text(json.dumps(data,indent=2))
