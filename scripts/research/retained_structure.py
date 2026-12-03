"""Build closed-bar structure features, freeze the retained selector, and export native inputs."""

from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.four_atlas_archive import load_bars
from scripts.research.retained_ai import FEATURES, candidate_rows, feature_vector, fit_logistic, ledger_labels
from src.research.market_study import atr
from src.research.structure import compute


STRUCTURE_FEATURES = ("trend_alignment", "signed_range_position", "range_width_atr")
PIVOT_LENGTH = 5
COVERAGE_QUANTILE = .20


def closed_structure(bars):
    """Return H/L structure known at the next bar, plus two independent entry ideas."""
    structure = compute(bars, length=PIVOT_LENGTH)
    high, low, close, opening = (bars[name] for name in ("high", "low", "close", "open"))
    vol = atr(bars, 14)
    previous_high = np.r_[np.nan, structure["pivot_high_val"][:-1]]
    previous_low = np.r_[np.nan, structure["pivot_low_val"][:-1]]
    prior_vol = np.r_[np.nan, vol[:-1]]
    width = previous_high - previous_low
    valid = np.isfinite(width) & (width > 0) & np.isfinite(prior_vol) & (prior_vol > 0)
    range_position = np.zeros(len(bars))
    range_width = np.zeros(len(bars))
    np.divide(2 * close-previous_high-previous_low, width, out=range_position, where=valid)
    np.divide(width, prior_vol, out=range_width, where=valid)
    recent_break = np.maximum.accumulate(np.where(structure["event"] != 0, np.arange(len(bars)), -1))
    state = np.where(recent_break >= 0, structure["trend"], 0)
    retest = np.zeros(len(bars), dtype=np.int8)
    failed = np.zeros(len(bars), dtype=np.int8)
    pending_side, pending_level, pending_bar = 0, 0., -1

    for i in range(8, len(bars)):
        if bars["time"][i]-bars["time"][i-1] != 900 or not valid[i]:
            pending_side = 0
            continue
        v, ph, pl = prior_vol[i], previous_high[i], previous_low[i]
        if pending_side:
            distance = pending_side * (close[i]-pending_level)
            if i-pending_bar > 8 or distance < -.20*v:
                pending_side = 0
            else:
                extreme = low[i] if pending_side > 0 else high[i]
                near_level = abs(extreme-pending_level) <= .25*v
                with_break = pending_side * (close[i]-opening[i]) > 0
                if near_level and distance >= .10*v and with_break:
                    retest[i] = pending_side
                    pending_side = 0
        if close[i-1] <= ph and close[i] >= ph+.10*v:
            pending_side, pending_level, pending_bar = 1, ph, i
        elif close[i-1] >= pl and close[i] <= pl-.10*v:
            pending_side, pending_level, pending_bar = -1, pl, i

        recent_contiguous = bars["time"][i-1] - bars["time"][i-8] == 7*900
        in_range = (recent_contiguous and 2 <= range_width[i] <= 6
                    and abs(close[i-1]-close[i-8]) <= 1.75*v)
        if in_range and pl+.10*v <= close[i] <= ph-.10*v:
            if low[i] <= pl-.12*v and high[i] < ph+.12*v and close[i] > opening[i]:
                failed[i] = 1
            elif high[i] >= ph+.12*v and low[i] > pl-.12*v and close[i] < opening[i]:
                failed[i] = -1

    return pd.DataFrame({
        "utc_block": bars["time"]+900, "state": state, "range_position": np.clip(range_position, -2, 2),
        "range_width_atr": np.clip(range_width, 0, 20), "is_valid": valid,
        "prior_high": previous_high, "prior_low": previous_low, "prior_atr": prior_vol,
        "retest": retest, "failed_break": failed,
    }).set_index("utc_block")


def candidate_features(path, structure):
    for timestamp, key, row in candidate_rows([path]):
        block = timestamp//900_000*900
        direction = key[2]
        context = structure.loc[block] if block in structure.index else None
        if row["features_valid"] != "1" or context is None or not context.is_valid:
            yield timestamp, key, block, None
            continue
        values = np.r_[feature_vector(row), direction*context.state,
                       direction*context.range_position, context.range_width_atr]
        yield timestamp, key, block, values


def train_and_export(input_dir, output_dir, extra_cost):
    training_structure = closed_structure(load_bars(2024).m15)
    cutoff = int(pd.Timestamp("2025-01-01", tz="UTC").timestamp()) * 1000
    sources = Path("research/results/retained_early_years")
    labels = ledger_labels([sources / f"2024_{leg}_phase_split_early_trades.csv"
                            for leg in ("filtered", "london")], cutoff, 100, extra_cost)
    data, outcomes, days = [], [], set()
    for timestamp, key, _, values in candidate_features(candidates(input_dir, 2024), training_structure):
        if timestamp >= cutoff:
            raise ValueError("The training file contains observations after the frozen cutoff")
        if values is not None and key in labels and labels[key][0] == timestamp:
            data.append(values)
            outcomes.append(labels[key][1] > 0)
            days.add(timestamp//86_400_000)
    wins = np.asarray(outcomes, dtype=bool)
    if min(int(wins.sum()), int((~wins).sum())) < 20 or len(days) < 40:
        raise ValueError("Insufficient independent, exactly matched training observations")
    features = np.asarray(data)
    intercept, weights = fit_logistic(features, wins)
    threshold = float(np.quantile(intercept + features @ weights, COVERAGE_QUANTILE))
    model = dict(features=list(FEATURES + STRUCTURE_FEATURES), intercept=float(intercept),
                 weights=weights.tolist(), threshold=threshold, training_rows=len(data),
                 training_days=len(days), positive_labels=int(wins.sum()), extra_cost_per_lot=extra_cost,
                 threshold_training_quantile=COVERAGE_QUANTILE)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir/"structure_model.json").write_text(json.dumps(model, indent=2), encoding="utf-8")
    print(f"Frozen structure model: {len(data)} labelled setups on {len(days)} days", flush=True)

    for year in (2025, 2026):
        frame = closed_structure(load_bars(year).m15)
        first = int(pd.Timestamp(f"{year}-01-01", tz="UTC").timestamp())
        end = int(pd.Timestamp("2026-11-01" if year == 2026 else "2026-01-01", tz="UTC").timestamp())
        scored = {}
        missing = 0
        for _, key, block, values in candidate_features(candidates(input_dir, year), frame):
            if block in scored:
                raise ValueError("The retained frozen schedule expected one candidate per block")
            keep = values is not None and intercept + values @ weights >= threshold
            missing += values is None
            scored[block] = (key[1], key[2], int(keep))
        index = frame.index
        slots = index % 86400 // 60
        weekdays = (index // 86400 + 3) % 7
        active = (index >= first) & (index < end) & (weekdays < 5) & (slots >= 435) & (slots <= 990)
        frame = frame.loc[active & ((frame.retest != 0) | (frame.failed_break != 0)), ["retest", "failed_break"]]
        events = {int(block): (int(row.retest), int(row.failed_break)) for block, row in frame.iterrows()}
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(("utc_block", "retained_magic", "retained_direction", "keep", "retest", "failed_break"))
        for block in sorted(scored.keys() | events.keys()):
            writer.writerow((block, *scored.get(block, (0, 0, 0)), *events.get(block, (0, 0))))
        path = output_dir / f"RetainedStructure_{year}_V2.csv"
        path.write_text(output.getvalue().rstrip("\n"), encoding="ascii", newline="\n")
        print(year, f"legacy={len(scored)} kept={sum(row[2] for row in scored.values())} missing={missing}",
              f"retests={int((frame.retest!=0).sum())} failed_breaks={int((frame.failed_break!=0).sum())}", flush=True)


def candidates(root, year):
    return root / f"RetainedAiResearch_{year}_portfolio_control_mask5_phase_split_AIControl_candidates.csv"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--extra-cost-per-lot", type=float, default=200.)
    args = parser.parse_args()
    if not np.isfinite(args.extra_cost_per_lot) or args.extra_cost_per_lot < 0:
        parser.error("The extra cost must be finite and nonnegative")
    train_and_export(args.capture_dir, args.output_dir, args.extra_cost_per_lot)


if __name__ == "__main__":
    main()
