"""Audit the existing MT5 comparison for phase boundaries and cost headroom."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.four_atlas_lifecycle import DAY
from scripts.research.retained_native_account import metrics


def benchmark(ledger: pd.DataFrame, evidence: dict) -> dict:
    required = {"experiment", "entry_time_ms", "exit_time_ms", "lots", "net_pl",
                "entered_after_modeled_stage_end"}
    if missing := required.difference(ledger.columns):
        raise ValueError(f"Ledger is missing fields: {sorted(missing)}")
    if not pd.api.types.is_bool_dtype(ledger.entered_after_modeled_stage_end.dtype):
        raise ValueError("Stage-end flags must be boolean")
    if (not np.isfinite(ledger[["entry_time_ms", "exit_time_ms", "lots", "net_pl"]]).all().all()
            or ledger.lots.le(0).any() or ledger.exit_time_ms.lt(ledger.entry_time_ms).any()):
        raise ValueError("Invalid trade timestamp, size, or P&L")
    if ledger.experiment.isna().any():
        raise ValueError("Ledger contains trades without an experiment")

    groups = dict(tuple(ledger.groupby("experiment")))
    evaluations = {}
    for name, run in evidence["summaries"].items():
        if run["phase"] != "evaluation":
            continue
        rows = groups.get(name, ledger.iloc[:0])
        if len(rows) != run["trades"] or abs(rows.net_pl.sum() - run["net"]) >= 0.01:
            raise ValueError(f"Published totals do not reconcile for {name}")

        after_end = rows.entered_after_modeled_stage_end
        boundary = run["stop_or_pass_time"]
        if boundary is None:
            if after_end.any():
                raise ValueError(f"Missing modeled phase boundary for {name}")
            closed_in_phase = rows
        else:
            timestamp = pd.Timestamp(boundary)
            if timestamp.tzinfo is None:
                raise ValueError(f"Phase boundary needs a timezone for {name}")
            cutoff = timestamp.value // 1_000_000
            if not after_end.eq(rows.entry_time_ms.gt(cutoff)).all():
                raise ValueError(f"Phase-end labels do not reconcile for {name}")
            closed_in_phase = rows.loc[rows.exit_time_ms.le(cutoff)]

        evaluations[name] = {
            "status": run["status"],
            "full_window_net": float(rows.net_pl.sum()),
            "closed_in_phase_net": float(closed_in_phase.net_pl.sum()),
            "closed_in_phase_trades": len(closed_in_phase),
            "entries_after_phase_end": int(after_end.sum()),
            "pnl_from_entries_after_phase_end": float(rows.loc[after_end, "net_pl"].sum()),
            "positions_spanning_phase_end": len(rows) - len(closed_in_phase) - int(after_end.sum()),
        }

    funded = {}
    for window, matched in evidence["monte_carlo"].items():
        if not window.endswith("_funded"):
            continue
        start, end = (pd.Timestamp(matched[key], tz="UTC").value // 1_000_000
                      for key in ("start", "end_exclusive"))
        comparisons = {}
        for version, expected in zip(("rules", "ai"), matched["matched_net"], strict=True):
            name = f"{window}_{version}"
            rows = groups[name]
            first_trade = rows.entry_time_ms.min()
            payouts = evidence["summaries"][name]["payouts"]
            rows = rows.loc[rows.entry_time_ms.ge(start) & rows.exit_time_ms.lt(end)]
            if abs(rows.net_pl.sum() - expected) >= 0.01:
                raise ValueError(f"Matched funded window does not reconcile for {window} {version}")
            lots = float(rows.lots.sum())
            cash = float(rows.net_pl.sum())
            comparisons[version] = {
                "first_payout_days_after_first_trade": (
                    int((pd.Timestamp(payouts[0]["time"]).value // 1_000_000 - first_trade) // DAY)
                    if payouts else None
                ),
                "scenarios": {
                    charge: metrics(rows.assign(net_pl=rows.net_pl - charge * rows.lots))
                    for charge in (0, 50, 100)
                },
                "extra_cost_to_zero_net_usd_per_lot": (
                    cash / lots if lots and cash > 0 else None
                ),
            }
        funded[window] = {"start": matched["start"], "end_exclusive": matched["end_exclusive"],
                          **comparisons}
    return {
        "evaluations": evaluations,
        "matched_funded_cost_sensitivity": funded,
        "cost_sensitivity_method": "Additional USD per lot on the same closed trades. "
                                   "Fills, drawdown and payouts are not replayed.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_directory", type=Path)
    args = parser.parse_args()
    ledger = pd.read_csv(args.evidence_directory / "trades.csv")
    evidence = json.loads((args.evidence_directory / "summary.json").read_text(encoding="utf-8"))
    print(json.dumps(benchmark(ledger, evidence), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
