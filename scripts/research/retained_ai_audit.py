"""Reconcile the retained AI A/B test and replay both paths under Atlas rules."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.research.ema_stack_native_report import calendar_shape, distribution
from scripts.research.four_atlas_lifecycle import audit_trade_ledger
from scripts.research.luna_six_month_audit import read_report
from scripts.research.retained_ai import check_native_scores
from scripts.research.retained_native_account import NativeAccount, comparable, normalize, read_export


def analyze(stem, start, end, phase):
    header, report_deals = read_report(stem.with_suffix(".htm"))
    fills = read_export(stem.with_name(stem.name + "_deals.csv"))
    if len(fills) != len(report_deals):
        raise ValueError(f"HTML and native export deal counts differ for {stem.name}")
    for row, report in zip(fills.itertuples(index=False), report_deals, strict=True):
        if row.order != report["order"] or abs(row.price - report["price"]) >= .00051:
            raise ValueError(f"HTML and native export fills differ for {stem.name}")
    trades = normalize(fills)
    if trades.empty:
        trades = pd.DataFrame(columns=["net_pl", "lots", "exit_time_ms", "entry_time_ms", "strategy", "is_buy"])
    net = float(trades.net_pl.sum())
    if abs(net - float(header["Total Net Profit"].replace(" ", ""))) >= .011:
        raise ValueError(f"Native P&L does not reconcile for {stem.name}")
    start_time, end_time = (int(pd.Timestamp(value, tz="UTC").timestamp()) for value in (start, end))
    if end_time <= start_time or not trades.entry_time_ms.between(start_time * 1000, end_time * 1000 - 1).all():
        raise ValueError(f"Invalid audit window for {stem.name}")
    adjusted = comparable(trades) if len(trades) else trades
    cfg = dict(name=stem.name, phase=phase, start=start_time, end_exclusive=end_time)
    result = {}
    for label, rows in (("native", trades), ("standard_costs", adjusted)):
        params = cfg | {"net": float(rows.net_pl.sum())}
        report = (audit_trade_ledger(params, rows, NativeAccount, False) if label == "native" else
                  audit_trade_ledger(params, rows))
        result[label] = distribution(rows) | report
    if start.endswith("-01-01"):
        result["standard_costs"]["calendar"] = calendar_shape(adjusted, int(start[:4]), end)
    return result, adjusted


def decision_impact(control, selected):
    def entries(rows):
        keys = ["strategy", "is_buy", "entry_time_ms"]
        if rows.duplicated(keys).any():
            raise ValueError("Cannot attribute overlapping fills to one candidate")
        return rows.set_index(keys).net_pl

    fixed, scored = entries(control), entries(selected)
    skipped = fixed[~fixed.index.isin(scored.index)]
    added = scored[~scored.index.isin(fixed.index)]
    return dict(control_only=len(skipped), ai_only=len(added),
                control_only_winners=int((skipped > 0).sum()), control_only_losses=int((skipped < 0).sum()),
                control_only_net=float(skipped.sum()), ai_only_net=float(added.sum()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", type=Path, required=True, help="Path to report without extension")
    parser.add_argument("--selected", type=Path, required=True, help="Path to report without extension")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True, help="Exclusive UTC date")
    parser.add_argument("--phase", choices=("evaluation", "funded"), default="evaluation")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    score_ledger = args.selected.with_name(args.selected.name + "_candidates.csv")
    parity = check_native_scores(args.model, score_ledger)
    fixed, fixed_rows = analyze(args.control, args.start, args.end, args.phase)
    ai, ai_rows = analyze(args.selected, args.start, args.end, args.phase)
    result = {"control": fixed, "ai": ai, "score_parity": parity,
              "decision_impact": decision_impact(fixed_rows, ai_rows)}
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    for name, result in (("control", fixed), ("ai", ai)):
        adjusted = result["standard_costs"]
        print(name, f"trades={adjusted['trades']} net={adjusted['net']:.2f}",
              f"PF={adjusted['pf']} Atlas={adjusted['atlas']['status']}")


if __name__ == "__main__":
    main()
