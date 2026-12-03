"""Fit and verify the offline model used by the retained native MT5 research EA."""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit


SCHEMA = "retained_ai_v1"
FEATURES = ("is_london", "spread_atr", "atr_fraction", "signed_body_atr", "signed_trend_atr")
STRATEGIES = {"ASIAN_RANGE_FILTERED_V6": 7320, "LONDON_MOMENTUM_TIGHT_V6": 7324}
DAY_MS = 86_400_000


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def minute_key(timestamp, magic, direction):
    return timestamp // 60_000, magic, direction


def feature_vector(row):
    return np.array([int(row["magic"]) == 7324, *(float(row[name]) for name in FEATURES[1:])])


def candidate_rows(paths):
    seen = set()
    for path in paths:
        for row in read_rows(path):
            timestamp, magic, direction = (int(row[key]) for key in ("decision_ms", "magic", "direction"))
            if magic not in STRATEGIES.values() or direction not in (-1, 1):
                raise ValueError(f"Unexpected strategy or direction in {path}")
            key = minute_key(timestamp, magic, direction)
            if key in seen:
                raise ValueError(f"Duplicate candidate minute/strategy/direction in {path}: {key}")
            seen.add(key)
            yield timestamp, key, row


def ledger_labels(paths, cutoff, contract_size, extra_cost):
    labels = {}
    for path in paths:
        for row in read_rows(path):
            if row["entry_ms_exact"] != "True" or row["exit_ms_exact"] != "True":
                continue
            if row["exit_reason"] not in ("SL", "TP", "EXPERT"):
                continue  # Exclude end-of-test liquidations and unknown exit reasons.
            entry, exit_time = int(row["entry_time_ms"]), int(row["exit_time_ms"])
            if not 0 < entry < exit_time < cutoff:
                continue
            magic = STRATEGIES[row["strategy"]]
            if row["is_buy"] not in ("True", "False"):
                raise ValueError(f"Invalid trade direction in {path}")
            key = minute_key(entry, magic, 1 if row["is_buy"] == "True" else -1)
            if key in labels:
                raise ValueError(f"Duplicate trade label {key}. Supply one run per strategy and window.")
            lots = float(row["lots"])
            price, stop = float(row["entry_price"]), float(row["initial_sl"])
            risk = abs(price - stop) * lots * contract_size
            net = float(row["net_pl"]) - lots * extra_cost
            if lots <= 0 or price <= 0 or stop <= 0 or risk <= 0 or not np.isfinite([risk, net]).all():
                raise ValueError(f"Invalid risk or net result in {path}: {key}")
            labels[key] = entry, net / risk
    return labels


def train(candidates, labels, cutoff, min_r):
    features, outcomes, days = [], [], set()
    counts = Counter()
    for timestamp, key, row in candidates:
        if timestamp >= cutoff:
            raise ValueError("Training candidates contain dates on or after the test cutoff.")
        counts["candidates"] += 1
        if row["features_valid"] != "1":
            counts["invalid_features"] += 1
            continue
        # Exact native tick equality prevents joining two different setups in one minute.
        if key not in labels or labels[key][0] != timestamp:
            counts["unlabelled"] += 1
            continue
        values = feature_vector(row)
        if not np.isfinite(values).all():
            raise ValueError(f"Non-finite feature values for {key}")
        features.append(values)
        outcomes.append(labels[key][1])
        days.add(timestamp // DAY_MS)
    counts.update(labelled=len(outcomes), labelled_days=len(days), available_labels=len(labels))
    y = np.asarray(outcomes)
    wins = y > 0
    counts.update(wins=int(wins.sum()), nonwins=int((~wins).sum()))
    if len(days) < 40 or min(counts["wins"], counts["nonwins"]) < 20:
        raise ValueError(f"Insufficient labelled training sample: {dict(counts)}")
    intercept, weights = fit_logistic(np.asarray(features), wins)
    model = [cutoff, y[wins].mean(), y[~wins].mean(), min_r, intercept, *weights]
    return model, dict(counts)


def fit_logistic(data, wins):
    mean, scale = data.mean(axis=0), data.std(axis=0)
    scale[scale == 0] = 1
    design = np.column_stack([np.ones(len(data)), (data - mean) / scale])

    def loss(beta):
        logits = design @ beta
        penalty = beta.copy()
        penalty[0] = 0  # Keep the intercept unpenalized.
        cost = np.sum(np.logaddexp(0, logits) - wins * logits) + 0.5 * (penalty @ penalty)
        return cost, design.T @ (expit(logits) - wins) + penalty

    fitted = minimize(loss, np.zeros(design.shape[1]), jac=True, method="L-BFGS-B")
    if not fitted.success or not np.isfinite(fitted.x).all():
        raise ValueError(f"Model fitting failed: {fitted.message}")
    weights = fitted.x[1:] / scale
    return fitted.x[0] - weights @ mean, weights


def check_native_scores(model_path, candidate_path):
    with model_path.open(newline="", encoding="ascii") as stream:
        version, cutoff, win, loss, threshold, intercept, *tail = next(csv.reader(stream))
    if version != SCHEMA or len(tail) != len(FEATURES) + 1 or tail[-1] != "end":
        raise ValueError("Invalid model schema")
    win, loss, threshold, intercept = map(float, (win, loss, threshold, intercept))
    weights = np.asarray(tail[:-1], dtype=float)
    groups = defaultdict(list)
    max_error, scored_count = 0.0, 0
    for timestamp, _, row in candidate_rows([candidate_path]):
        scored = row["features_valid"] == "1" and timestamp >= int(cutoff)
        if scored != (row["score_present"] == "1"):
            raise ValueError(f"Unexpected score availability at {timestamp}")
        expected = -math.inf
        if scored:
            logit = np.clip(intercept + weights @ feature_vector(row), -60, 60)
            p = expit(logit)
            expected = p * win + (1 - p) * loss
            error = abs(float(row["expected_r"]) - expected)
            if not math.isfinite(error) or error > 1e-9:
                raise ValueError(f"Native and Python scores differ at {timestamp}: {error}")
            scored_count += 1
            max_error = max(error, max_error)
        groups[timestamp].append((expected, row["policy_selected"] == "1", row["baseline_selected"] == "1"))
    if not scored_count:
        raise ValueError("No valid out-of-sample rows were scored")
    counts = Counter(decision_times=len(groups), scored_candidates=scored_count)
    for timestamp, entries in groups.items():
        best = max(range(len(entries)), key=lambda index: entries[index][0])
        wanted = [best] if entries[best][0] > threshold else []
        found = [index for index, entry in enumerate(entries) if entry[1]]
        baseline = [index for index, entry in enumerate(entries) if entry[2]]
        if found != wanted or len(baseline) != 1:
            raise ValueError(f"Unexpected selection at {timestamp}: {found} versus {wanted}")
        counts["abstained"] += not found
        counts["changed_candidate"] += bool(found) and found != baseline
        counts["competing_decisions"] += len(entries) > 1
    return dict(counts, maximum_score_difference=max_error)


def check_baseline(reference, control, candidates):
    fields = ("time_msc", "magic", "type", "entry", "volume", "price", "profit", "commission",
              "swap", "fee", "sl", "tp", "reason", "symbol")
    base, actual = read_rows(reference), read_rows(control)
    if not base or len(base) != len(actual):
        raise ValueError(f"Mismatched or empty deal ledgers: {len(base)} versus {len(actual)}")
    for index, (left, right) in enumerate(zip(base, actual, strict=True), start=1):
        if any(left[field] != right[field] for field in fields):
            raise ValueError(f"Baseline deal differs at row {index}")
    groups = Counter()
    winner = Counter()
    for timestamp, _, row in candidate_rows([candidates]):
        if row["baseline_selected"] != row["policy_selected"] or row["score_present"] != "0":
            raise ValueError(f"Capture mode changed the selection at {timestamp}")
        groups[timestamp] += 1
        winner[timestamp] += int(row["policy_selected"])
    if not groups or any(value != 1 for value in winner.values()):
        raise ValueError("Capture mode requires one fixed-priority selection per decision")
    return {"identical_deals": len(actual), "candidates": sum(groups.values()),
            "decisions": len(groups), "competing_decisions": sum(n > 1 for n in groups.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    fit = commands.add_parser("fit")
    fit.add_argument("--candidates", nargs="+", type=Path, required=True)
    fit.add_argument("--trades", nargs="+", type=Path, required=True)
    fit.add_argument("--valid-from", type=date.fromisoformat, required=True)
    fit.add_argument("--contract-size", type=float, required=True)
    fit.add_argument("--extra-cost-per-lot", type=float, required=True)
    fit.add_argument("--min-expected-r", type=float, default=0.0)
    fit.add_argument("--output", type=Path, required=True)
    baseline = commands.add_parser("verify-baseline")
    baseline.add_argument("reference_deals", type=Path)
    baseline.add_argument("control_deals", type=Path)
    baseline.add_argument("candidate_ledger", type=Path)
    score = commands.add_parser("verify-scores")
    score.add_argument("model", type=Path)
    score.add_argument("candidate_ledger", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "fit":
            numeric = [args.contract_size, args.extra_cost_per_lot, args.min_expected_r]
            if not all(math.isfinite(value) and value >= 0 for value in numeric) or args.contract_size == 0:
                raise ValueError("Use a positive contract size and nonnegative finite costs and threshold")
            cutoff = int(datetime.combine(args.valid_from, datetime.min.time(), tzinfo=UTC).timestamp() * 1000)
            labels = ledger_labels(args.trades, cutoff, args.contract_size, args.extra_cost_per_lot)
            model, result = train(candidate_rows(args.candidates), labels, cutoff, args.min_expected_r)
            with args.output.open("x", encoding="ascii", newline="") as stream:
                stream.write(",".join([SCHEMA, *(format(value, ".17g") for value in model), "end"]))
            result.update(model=str(args.output), valid_from=str(args.valid_from), features=FEATURES,
                          extra_cost_per_lot=args.extra_cost_per_lot)
        elif args.command == "verify-baseline":
            result = check_baseline(args.reference_deals, args.control_deals, args.candidate_ledger)
        else:
            result = check_native_scores(args.model, args.candidate_ledger)
    except (KeyError, ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
