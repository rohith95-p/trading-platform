"""Compare new frozen signals alongside both retained funded trade ledgers."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.research.four_atlas_lifecycle import Account, audit_trade_ledger
from scripts.research.retained_native_account import comparable, metrics, normalize, read_export
from scripts.research.retained_structure_audit import WeeklyAccessAccount
from scripts.research.ten_xau_setups import simulate, year_dates


def one_position(base, extra):
    combined = pd.concat([base.assign(priority=0),extra.assign(priority=1)],ignore_index=True)
    ordered = combined.sort_values(["entry_time_ms","priority"],kind="stable")
    last_exit = -1
    accepted = []
    for row in ordered.itertuples():
        if row.entry_time_ms > last_exit:
            accepted.append(row.Index)
            last_exit = row.exit_time_ms
    positions = ordered.loc[accepted].copy()
    positions["ticket"] = range(1,len(positions)+1)
    return positions, {"retained_skipped":len(base)-int(positions.priority.eq(0).sum()),
                       "extra_skipped":len(extra)-int(positions.priority.eq(1).sum()),
                       "extra_fills":int(positions.priority.eq(1).sum()),
                       "extra_net":float(positions.loc[positions.priority.eq(1),"net_pl"].sum())}


def funded_audit(name, start, end, positions):
    cfg = dict(name=name,phase="funded",start=int(pd.Timestamp(start,tz="UTC").timestamp()),
               end_exclusive=int(pd.Timestamp(end,tz="UTC").timestamp()),net=float(positions.net_pl.sum()))
    result = metrics(positions)
    for schedule,account in (("standard",Account),("weekly",WeeklyAccessAccount)):
        audit = audit_trade_ledger(cfg,positions,account_type=account)["atlas"]
        result[schedule] = {key:audit[key] for key in ("status","time","modeled_payouts","modeled_cash_received",
                                                       "max_equity_drawdown_pct","deductions")}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screen",type=Path,required=True)
    parser.add_argument("--native-archive",type=Path,required=True)
    args = parser.parse_args()
    screen = json.loads((args.screen/"screen.json").read_text(encoding="utf-8"))
    portfolio = {}
    funded_start = {(2025,"original"):"2025-04-29",(2025,"ai"):"2025-06-03",
                    (2026,"original"):"2026-03-20",(2026,"ai"):"2026-03-20"}
    for year in (2025,2026):
        files = {
            "original":Path("research/results/guarded_retained_mt5")/f"{year}_portfolio_funded_mask5_phase_split_m01d01x5_deals.csv",
            "ai":args.native_archive/f"RetainedStructureResearch_{year}_portfolio_funded_enhanced_mask5_phase_split_StructureV2_deals.csv",
        }
        _,end = year_dates(year)
        portfolio[year] = {}
        for book,path in files.items():
            start = funded_start[year,book]
            base = comparable(normalize(read_export(path)))
            assert base.entry_time_ms.ge(pd.Timestamp(start,tz="UTC").value//1_000_000).all()
            case = {"funded_start":start,"benchmark":funded_audit(book,start,end,base),"additions":{}}
            for name in screen["eligible"]:
                events = pd.read_csv(args.screen/f"{name}_{year}_events.csv",index_col=0,parse_dates=True)
                candidate = simulate(events,name,year,lots=.01,start_date=start)
                merged,overlap = one_position(base,candidate)
                case["additions"][name] = funded_audit(name,start,end,merged) | overlap
                print(year,book,name,round(case["additions"][name]["net"],2),
                      case["additions"][name]["weekly"]["modeled_cash_received"],flush=True)
            portfolio[year][book] = case
    (args.screen/"portfolio_overlay.json").write_text(json.dumps(portfolio,indent=2,allow_nan=False),encoding="utf-8")


if __name__ == "__main__":
    main()
