"""Audit native market-structure comparisons through Atlas evaluation and weekly payouts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.research.ema_stack_native_report import distribution
from scripts.research.four_atlas_lifecycle import Account, audit_trade_ledger
from scripts.research.luna_six_month_audit import read_report
from scripts.research.retained_native_account import comparable, normalize, read_export


class WeeklyAccessAccount(Account):
    first_payout_days = 14
    recurring_payout_days = 7
    gross_for_standard_payout = 111.12


def check_structure_log(stem, rows, vector_path):
    log_path = stem.with_name(stem.name + "_structure.csv")
    if not log_path.exists():
        if vector_path is not None:
            raise ValueError(f"Missing native selection ledger for {stem}")
        return None
    if vector_path is None:
        raise ValueError("A frozen vector is required to audit structure decisions")
    log = pd.read_csv(log_path)
    vectors = pd.read_csv(vector_path).set_index("utc_block")
    if log.utc_block.duplicated().any():
        raise ValueError(f"Multiple decisions in one candle for {stem}")
    if not (log.time_msc // 900_000 * 900 == log.utc_block).all():
        raise ValueError(f"Native decisions are outside their declared candle for {stem}")
    source = vectors.reindex(log.utc_block.to_numpy()).fillna(0).reset_index(drop=True)
    for column in ("retest", "failed_break"):
        if not log[column].eq(source[column]).all():
            raise ValueError(f"Native {column} flags differ from the frozen vector for {stem}")
    legacy = log.retained_magic.ne(0)
    matches = ~legacy | (log.retained_magic.eq(source.retained_magic)
                         & log.retained_direction.eq(source.retained_direction))
    if not log.signal_match.astype(bool).eq(matches).all():
        raise ValueError(f"Native retained decisions were joined incorrectly for {stem}")
    rejected = legacy & log.chosen_magic.eq(log.retained_magic) & (~matches | source.keep.eq(0))
    if rejected.any():
        raise ValueError(f"A rejected retained signal was sent to execution for {stem}")
    setups = {"STRUCTURE_BREAK_RETEST": 7331, "STRUCTURE_FAILED_BREAK": 7332}
    decisions = log.set_index("utc_block")
    for strategy, magic in setups.items():
        filled = rows[rows.strategy.eq(strategy)]
        joins = decisions.reindex(filled.entry_time_ms // 900_000 * 900)
        if not joins.chosen_magic.eq(magic).all() or not (
            joins.chosen_direction.to_numpy() == filled.is_buy.to_numpy().astype(int)*2-1
        ).all():
            raise ValueError(f"New native fills disagree with the selected closed-candle signal for {stem}")
    new = log.chosen_magic.isin(setups.values())
    return dict(decisions=len(log), unexpected_retained_signals=int((~matches).sum()),
                retained_candidates=int(legacy.sum()), model_vetoes=int((legacy & source.keep.eq(0)).sum()),
                new_candidates_chosen=int(new.sum()), new_fills=int(rows.strategy.isin(setups).sum()))


def audit(stem, start, end, phase, vector_path=None):
    header, report_deals = read_report(stem.with_suffix(".htm"))
    fills = read_export(stem.with_name(stem.name + "_deals.csv"))
    if len(fills) != len(report_deals):
        raise ValueError(f"HTML and export deal counts differ for {stem.name}")
    for row, report in zip(fills.itertuples(index=False), report_deals, strict=True):
        if row.order != report["order"] or abs(row.price - report["price"]) >= .00051:
            raise ValueError(f"HTML and export fills differ for {stem.name}")
    trades = normalize(fills)
    if trades.empty:
        trades = pd.DataFrame(columns=["net_pl", "lots", "exit_time_ms", "entry_time_ms", "strategy", "is_buy"])
    raw_net = float(trades.net_pl.sum())
    if abs(raw_net - float(header["Total Net Profit"].replace(" ", ""))) >= .011:
        raise ValueError(f"Native P&L does not reconcile for {stem.name}")
    start_ts, end_ts = (int(pd.Timestamp(day, tz="UTC").timestamp()) for day in (start, end))
    if end_ts <= start_ts or not trades.entry_time_ms.between(start_ts*1000, end_ts*1000-1).all():
        raise ValueError(f"Invalid audit dates for {stem.name}")
    decisions = check_structure_log(stem, trades, vector_path)
    adjusted = comparable(trades) if len(trades) else trades
    parameters = dict(name=stem.name, phase=phase, start=start_ts, end_exclusive=end_ts,
                      net=float(adjusted.net_pl.sum()))
    replay = audit_trade_ledger(parameters, adjusted, account_type=WeeklyAccessAccount)
    start_funded = None
    if phase == "evaluation" and replay["atlas"]["status"] == "passed":
        passed = pd.Timestamp(replay["atlas"]["time"]).tz_convert("UTC")
        start_funded = str((passed.normalize() + pd.offsets.BDay(1)).date())
    return distribution(adjusted) | replay | {
        "native_net": raw_net, "selection": decisions, "next_funded_start": start_funded,
        "payout_schedule": "Optional Access weekly add-on scenario, first 14 days and then every 7.",
        "by_strategy": {name: distribution(rows) for name, rows in adjusted.groupby("strategy")},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stem", type=Path)
    parser.add_argument("--vector", type=Path)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--phase", choices=("evaluation", "funded"), default="evaluation")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.stem, args.start, args.end, args.phase, args.vector)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    atlas = result["atlas"]
    print(args.stem.name, f"trades={result['trades']} net={result['net']:.2f}", f"PF={result['pf']}",
          f"Atlas={atlas['status']} cash={atlas['modeled_cash_received']}",
          f"funded_start={result['next_funded_start']}")


if __name__ == "__main__":
    main()
