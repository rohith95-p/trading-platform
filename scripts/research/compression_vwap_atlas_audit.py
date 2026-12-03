"""Check native MT5 signal fidelity, fills, costs and Atlas evaluation outcomes."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.compression_vwap_vectors import OUT
from scripts.research.ema_stack_native_report import PERIODS, calendar_shape, distribution
from scripts.research.four_atlas_lifecycle import audit_trade_ledger
from scripts.research.luna_six_month_audit import read_report
from scripts.research.retained_native_account import NativeAccount, comparable, normalize, read_export
from scripts.research.sar_structure_exit_vectors import SETUPS, YEARS


def audit(year, mode, setup=None, out=OUT, end_exclusive=None):
    end_exclusive = end_exclusive or PERIODS.get(year, f"{year+1}-01-01")
    name = f"CompressionVwapResearch_{year}_portfolio_{mode}"
    if setup:
        name += f"_{setup}"
    header, htm_fills = read_report(out / f"{name}.htm")
    csv_fills = read_export(out / f"{name}_deals.csv")
    if len(csv_fills) != len(htm_fills):
        raise ValueError(f"HTML and native deal counts disagree for {name}")
    for row, htm in zip(csv_fills.itertuples(index=False), htm_fills):
        if row.order != htm["order"] or abs(row.price - htm["price"]) >= .00051 or abs(row.volume-htm["volume"]) >= 1e-8:
            raise ValueError(f"HTML and CSV fill differ for {name}")
    rows = normalize(csv_fills)
    if rows.empty:
        rows = pd.DataFrame(columns=["net_pl", "entry_time_ms", "exit_time_ms", "initial_sl",
                                     "entry_price", "lots", "is_buy", "exit_reason"])
    native_net = float(rows.net_pl.sum())
    if abs(float(header["Total Net Profit"].replace(" ", "")) - native_net) >= .011:
        raise ValueError(f"Native net P&L does not reconcile for {name}")

    counters = pd.read_csv(out / f"{name}_screen.csv").iloc[0].to_dict()
    if counters["atlas_at_entry"] != (mode == "atlas") or counters.get("structure_mode", 0) != bool(setup):
        raise ValueError(f"Tester did not run the requested mode for {name}")
    if setup and counters.get("structure_stop_atr", 2.) != (1.5 if setup == "matrix15atr" else 2.):
        raise ValueError(f"Tester stop parameter does not match the frozen setup for {name}")
    if counters["fills_001"] + counters["fills_002"] != len(rows):
        raise ValueError(f"Native entry counter does not reconcile for {name}")
    vector_name = f"SarStructure_{year}_{setup}.csv" if setup else f"signals_{year}.csv"
    vector_frame = pd.read_csv(out / vector_name).set_index("entry_time")
    vectors = vector_frame["direction"]
    side = np.where(rows.is_buy, 1, -1)
    entry_bar = (rows.entry_time_ms // 900_000) * 900
    unmatched = int(np.count_nonzero(vectors.reindex(entry_bar).to_numpy() != side))
    if len(vectors) != counters["scheduled_signals"] or unmatched or counters["trigger_mismatch"]:
        raise ValueError(f"Native decisions do not match causal vector inputs for {name}")

    risk = (rows.entry_price - rows.initial_sl) * side * rows.lots * 100.0 + 5.0
    parameters = {
        "name": name,
        "phase": "evaluation",
        "start": int(pd.Timestamp(f"{year}-01-01", tz="UTC").timestamp()),
        "end_exclusive": int(pd.Timestamp(end_exclusive, tz="UTC").timestamp()),
    }
    native = audit_trade_ledger(parameters | {"net": native_net}, rows, NativeAccount, False)
    normalized = comparable(rows) if len(rows) else rows
    costs = audit_trade_ledger(parameters | {"net": float(normalized.net_pl.sum())}, normalized)
    result = {
        "year": year,
        "mode": mode,
        "native_mt5": header,
        "native_entry_gate": counters,
        "vector_unmatched_fills": unmatched,
        "risk_cap_exceptions": int((risk > 35.00001).sum()),
        "native": distribution(rows) | native,
        "standard_costs": distribution(normalized) | costs | {
            "calendar": calendar_shape(normalized, year, end_exclusive),
        },
    }
    if mode == "atlas":
        result["native_state_agrees"] = counters["state"] == native["atlas"]["status"]
    if setup:
        stop_count = int(rows.exit_reason.eq("SL").sum())
        explicit_closes = sum(counters[key] for key in ("structure_closes", "time_closes", "rule_closes"))
        if explicit_closes + stop_count != len(rows):
            raise ValueError(f"Unexplained final or manually closed trades for {name}")
        result["exits"] = {
            "stop": stop_count,
            "signal": counters["structure_closes"],
            "time": counters["time_closes"],
            "atlas": counters["rule_closes"],
            "maximum_minutes": float((rows.exit_time_ms - rows.entry_time_ms).max() / 60_000) if len(rows) else None,
        }
    (out / f"{name}_audit.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int, choices=YEARS)
    parser.add_argument("mode", choices=("atlas", "control"))
    parser.add_argument("--setup", choices=SETUPS)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--end-exclusive")
    args = parser.parse_args()
    row = audit(args.year, args.mode, args.setup, args.out, args.end_exclusive)
    costs = row["standard_costs"]
    print(args.year, args.mode, row["native_entry_gate"]["state"], round(costs["net"], 2),
          costs["pf"], costs["atlas"]["status"], flush=True)


if __name__ == "__main__":
    main()
