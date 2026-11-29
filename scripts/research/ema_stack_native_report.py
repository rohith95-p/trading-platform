"""Reconcile the frozen EMA Stack MT5 evaluation runs and compare stop variants."""

from pathlib import Path
import json

import numpy as np
import pandas as pd

from scripts.research.four_atlas_lifecycle import audit_trade_ledger
from scripts.research.luna_six_month_audit import read_report
from scripts.research.retained_native_account import NativeAccount, comparable, metrics, normalize, read_export


OUT = Path("research/results/ema_stack_native_2026-11-27")
GOLD_TAPE_OUT = Path("research/results/gold_tape_native_2026-11-27")
STOPS = ("1.0", "1.5", "2.0")
PERIODS = {2025: "2026-01-01", 2026: "2026-11-01"}


def distribution(rows):
    result = metrics(rows)
    pnl = rows.net_pl
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    downside = float(np.sqrt(np.square(np.minimum(pnl.to_numpy(), 0.)).mean())) if len(pnl) else 0.
    result.update(
        average_win=float(wins.mean()) if len(wins) else None,
        average_loss=float(losses.mean()) if len(losses) else None,
        expectancy=float(pnl.mean()) if len(pnl) else None,
        worst_trade=float(pnl.min()) if len(pnl) else None,
        net_without_best=float(pnl.sum() - wins.max()) if len(wins) else float(pnl.sum()),
        sortino=float(pnl.mean()) / downside if downside else None,
    )
    return result


def calendar_shape(rows, year, end_exclusive=None):
    """Describe realized P&L on a common UTC calendar, including zero-trade periods."""
    start, end = pd.Timestamp(f"{year}-01-01"), pd.Timestamp(end_exclusive or PERIODS[year])
    if len(rows):
        closes = pd.to_datetime(rows.exit_time_ms, unit="ms")
        cash = pd.Series(rows.net_pl.to_numpy(), index=closes)
    else:
        cash = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    result = {}
    for label, frequency in (("months", "M"), ("full_weeks", "W-SUN")):
        periods = pd.period_range(start, end - pd.Timedelta(days=1), freq=frequency)
        if label == "full_weeks":
            periods = periods[(periods.start_time >= start) & (periods.end_time < end)]
        outcome = cash.groupby(cash.index.to_period(frequency)).sum().reindex(periods, fill_value=0.)
        values = outcome.to_numpy()
        result[label] = {
            "count": len(values),
            "positive": int(np.count_nonzero(values > 1e-8)),
            "negative": int(np.count_nonzero(values < -1e-8)),
            "zero": int(np.count_nonzero(np.abs(values) <= 1e-8)),
            "at_least_100_gross_trading_net": int(np.count_nonzero(values >= 100.)),
            "worst": float(values.min()) if len(values) else None,
            "pnl_by_period": {str(period.start_time.date()): round(float(value), 6)
                              for period, value in outcome.items()},
        }
    return result


def audit(year, stop, *, gold_tape_setup=None):
    if gold_tape_setup is None:
        out = OUT
        name = f"EMAStackResearch_{year}_portfolio_atr{stop.replace('.', 'p')}"
    else:
        out = GOLD_TAPE_OUT
        name = f"GoldTapeResearch_{year}_portfolio_setup{gold_tape_setup}"
    path = out / name
    header, booked = read_report(path.with_suffix(".htm"))
    exported = read_export(out / f"{name}_deals.csv")
    if len(exported) != len(booked):
        raise ValueError(f"Native fill count differs between HTML and CSV for {name}")
    for row, deal in zip(exported.itertuples(index=False), booked):
        if row.order != deal["order"] or abs(row.price - deal["price"]) >= .00051:
            raise ValueError(f"Native fill differs between HTML and CSV for {name}")

    rows = normalize(exported)
    if rows.empty:
        rows = pd.DataFrame(columns=["net_pl", "initial_sl", "entry_price", "lots", "is_buy"])
    net = float(rows.net_pl.sum())
    if abs(net - float(header["Total Net Profit"].replace(" ", ""))) >= .011:
        raise ValueError(f"Native net P&L does not reconcile for {name}")

    cfg = {
        "name": name,
        "phase": "evaluation",
        "start": int(pd.Timestamp(f"{year}-01-01", tz="UTC").timestamp()),
        "end_exclusive": int(pd.Timestamp(PERIODS[year], tz="UTC").timestamp()),
    }
    adjusted = comparable(rows) if len(rows) else rows
    screen = pd.read_csv(out / f"{name}_screen.csv").iloc[0].to_dict()
    if float(screen["stop_atr"]) != float(stop):
        raise ValueError(f"Native ATR setting does not match the planned variant for {name}")
    if int(screen["fills_001"] + screen["fills_002"]) != len(rows):
        raise ValueError(f"EA entry counters do not match closed positions for {name}")
    risk = ((rows.entry_price - rows.initial_sl) * np.where(rows.is_buy, 1., -1.)) * rows.lots * 100.
    risk += 5.
    result = {
        "year": year,
        "stop_atr": float(stop),
        "report": header,
        "screen": screen,
        "fill_risk_budget_plus_reserve": {
            "largest": float(risk.max()) if len(risk) else None,
            "above_35": int((risk > 35.00001).sum()),
            "missing_or_improper_stop": int((rows.initial_sl.le(0) | risk.le(5)).sum()),
        },
    }
    if gold_tape_setup is not None:
        if screen["setup"] != gold_tape_setup:
            raise ValueError(f"Native setup input differs from the planned case for {name}")
        candidate = {1: "new_york_reversal", 2: "impulse_retest", 3: "confirmed_swing_sweep",
                     4: "filtered_swing_sweep"}[gold_tape_setup]
        vectors = pd.read_csv(out / f"{year}_{candidate}_vector.csv", parse_dates=["utc"])
        by_bar = vectors.set_index("utc")[f"{candidate}_side"]
        accepted_at = pd.to_datetime(rows["entry_time_ms"], unit="ms", utc=True).dt.floor("15min") if len(rows) else []
        recorded_side = by_bar.reindex(accepted_at).to_numpy()
        agreement = (recorded_side == np.where(rows.is_buy, 1, -1))
        result["vector_parity"] = {"raw_candidates": len(vectors), "matched_native_entries": int(agreement.sum()),
                                   "unmatched_native_entries": int((~agreement).sum())}
    for label, fills, account_type, validate_cost in (
        ("native", rows, NativeAccount, False),
        ("standard_costs", adjusted, None, True),
    ):
        args = (cfg | {"net": float(fills.net_pl.sum())}, fills)
        path_audit = (audit_trade_ledger(*args, account_type, validate_cost)
                      if account_type else audit_trade_ledger(*args))
        result[label] = distribution(fills) | path_audit | {"calendar": calendar_shape(fills, year)}
    result["qualifies"] = (
        result["fill_risk_budget_plus_reserve"]["above_35"] == 0
        and result["fill_risk_budget_plus_reserve"]["missing_or_improper_stop"] == 0
        and result.get("vector_parity", {}).get("unmatched_native_entries", 0) == 0
        and all(result[mode]["net"] > 0 and (result[mode]["pf"] or 0.) >= 1.30
                and result[mode]["net_without_best"] > 0 and result[mode]["atlas"]["status"] == "passed"
                for mode in ("native", "standard_costs"))
    )
    rows.to_csv(out / f"{name}_trades.csv", index=False)
    (out / f"{name}_audit.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(name, result["native"]["net"], result["standard_costs"]["net"], result["qualifies"], flush=True)
    return result


def main():
    results = [audit(year, stop) for year in PERIODS for stop in STOPS]
    eligible = [row for row in results if row["year"] == 2025 and row["qualifies"]]
    winner = max(
        eligible,
        key=lambda row: (min(row[mode]["pf"] for mode in ("native", "standard_costs")),
                         -row["standard_costs"]["unrestricted"]["max_equity_drawdown_pct"]),
        default=None,
    )
    chosen = winner["stop_atr"] if winner else None
    confirmed = any(r["year"] == 2026 and r["stop_atr"] == chosen and r["qualifies"] for r in results)
    (OUT / "summary.json").write_text(
        json.dumps({"selected_2025_stop_atr": chosen, "confirmed_2026": confirmed, "results": results},
                   indent=2, allow_nan=False), encoding="utf-8",
    )


if __name__ == "__main__":
    main()
