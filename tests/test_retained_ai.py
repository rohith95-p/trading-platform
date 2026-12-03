import csv

import numpy as np
import pytest

from scripts.research.retained_ai import (
    DAY_MS,
    SCHEMA,
    candidate_rows,
    check_native_scores,
    minute_key,
    train,
)


def candidate(timestamp, body):
    return dict(
        decision_ms=timestamp, magic=7320, direction=1, spread_atr=0.07, atr_fraction=0.001,
        signed_body_atr=body, signed_trend_atr=0.1, features_valid="1", baseline_selected="1",
        policy_selected="0", score_present="1", expected_r=0,
    )


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def test_training_excludes_nonexact_labels_and_rejects_future_candidates(tmp_path):
    rows, labels = [], {}
    cutoff = 80 * DAY_MS
    for day in range(1, 61):
        timestamp = day * DAY_MS
        body = 1 if day % 2 == 0 else -1
        rows.append(candidate(timestamp, body))
        labels[minute_key(timestamp, 7320, 1)] = (timestamp + int(day == 1), body)
    path = tmp_path / "train.csv"
    write_csv(path, rows)

    model, counts = train(candidate_rows([path]), labels, cutoff, 0)
    assert counts["labelled"] == 59
    assert counts["unlabelled"] == 1
    assert model[0] == cutoff
    assert model[8] > 0  # Signed body is the only nonconstant predictor.
    assert np.isfinite(model).all()

    write_csv(path, [*rows, candidate(cutoff, 1)])
    with pytest.raises(ValueError, match="on or after"):
        train(candidate_rows([path]), labels, cutoff, 0)


def test_native_verifier_checks_abstention_and_ranking(tmp_path):
    timestamp = 100 * DAY_MS
    model = tmp_path / "model.csv"
    model.write_text(f"{SCHEMA},{timestamp},1,-1,0,0,0,0,0,1,0,end")
    path = tmp_path / "replay.csv"
    first = candidate(timestamp, -2)
    first["expected_r"] = np.tanh(-1)
    second = candidate(timestamp, 2)
    second.update(magic=7324, baseline_selected="0", policy_selected="1", expected_r=np.tanh(1))
    skipped = candidate(timestamp + 900_000, 0)
    write_csv(path, [first, second, skipped])
    result = check_native_scores(model, path)
    assert result["changed_candidate"] == 1
    assert result["competing_decisions"] == 1
    assert result["abstained"] == 1

    second["policy_selected"] = "0"
    write_csv(path, [first, second, skipped])
    with pytest.raises(ValueError, match="Unexpected selection"):
        check_native_scores(model, path)
