import numpy as np
import pandas as pd

from scripts.research.four_atlas_lifecycle import Account, DAY
from scripts.research.retained_structure import closed_structure
from scripts.research.retained_structure_audit import WeeklyAccessAccount
from scripts.research.retained_structure_stability import delayed_reentry, funded_news_guard


def test_structure_only_uses_bars_available_at_that_decision():
    size = 200
    bars = np.zeros(size, dtype=[(name, "f8") for name in ("open", "high", "low", "close")]
                    + [("time", "i8")])
    order = np.arange(size)
    bars["time"] = order * 900
    bars["close"] = 100 + 2 * np.sin(order * .32) + .012 * order
    bars["open"] = np.r_[bars["close"][0], bars["close"][:-1]]
    bars["high"] = np.maximum(bars["close"], bars["open"]) + .25
    bars["low"] = np.minimum(bars["close"], bars["open"]) - .25
    cutoff = 123
    expected = closed_structure(bars[:cutoff])
    full = closed_structure(bars)
    pd.testing.assert_frame_equal(full.iloc[:cutoff], expected)
    assert full.index[cutoff - 1] == bars["time"][cutoff - 1] + 900


def test_weekly_payout_changes_schedule_and_keeps_consistency():
    start = int(pd.Timestamp("2025-01-06", tz="UTC").timestamp() * 1000)
    weekly = WeeklyAccessAccount("funded", start, np.array([]))
    standard = Account("funded", start, np.array([]))
    assert weekly.wait_until == start + 14 * DAY
    assert standard.wait_until == start + 28 * DAY
    weekly.cycle.update({n: 35 for n in range(4)})
    weekly.lifetime.update(weekly.cycle)
    weekly.cash += 140
    weekly.maybe_pay(start + 14 * DAY)
    assert weekly.cash_paid == 0  # Best day is above 20% of this cycle.
    weekly.cycle[4] = weekly.lifetime[4] = 35
    weekly.cash += 35
    weekly.maybe_pay(start + 14 * DAY)
    assert weekly.cash_paid == 100
    assert weekly.payouts[0]["gross"] == 111.12
    assert weekly.wait_until == start + 21 * DAY


def test_failed_break_needs_next_close_deeper_inside_same_range():
    frame = pd.DataFrame({
        "failed_break": [1, 0, -1, 0, 1, 0, 1, 0],
        "prior_high": [12] * 8,
        "prior_low": [8] * 8,
        "close": [9, 10, 11, 10, 9, 12, 9, 10],
        "open": [8, 9, 12, 11, 8, 9, 8, 9],
    }, index=[0, 900, 1800, 2700, 3600, 4500, 5400, 7200])
    assert delayed_reentry(frame).tolist() == [0, 1, 0, -1, 0, 0, 0, 0]


def test_funded_news_guard_covers_late_retained_entry_and_exact_news_tick():
    frame = pd.DataFrame({
        "retained_magic": [7324, 7320, 7324], "retained_direction": [1, 1, -1],
        "keep": [1, 1, 1], "retest": [1, 1, 1], "failed_break": [0, -1, 0],
    }, index=[3600, 4500, 5400])
    guarded = funded_news_guard(frame, np.array([4500_000]))
    assert guarded.keep.tolist() == [0, 0, 1]
    assert guarded.retest.tolist() == [1, 0, 1]
    assert guarded.failed_break.tolist() == [0, 0, 0]
