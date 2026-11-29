"""Vectorize the frozen gold response signals on archived Exness M15 bars."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.four_atlas_archive import load_bars


OUT = Path("research/results/gold_tape_native_2026-11-27")


def confirmed_levels(values, reduction):
    """Carry the latest unique five-left, five-right pivot past its confirmation bar."""
    length = len(values)
    windows = np.lib.stride_tricks.sliding_window_view(values.to_numpy(), 11)
    center = windows[:, 5]
    extreme = reduction(windows, axis=1)
    pivot = (center == extreme) & (np.count_nonzero(windows == extreme[:, None], axis=1) == 1)
    confirmations = np.r_[np.full(10, np.nan), np.where(pivot, center, np.nan)]
    previous = pd.Series(confirmations, index=values.index).ffill().shift(2)
    ordinal = np.arange(length)
    last = pd.Series(np.where(np.isfinite(confirmations), ordinal, np.nan), index=values.index).ffill().shift(2)
    return previous.where(ordinal - last <= 1190)


def seeded_ema_from_closed(candles, period):
    """Compute the SMA-seeded EMA over the preceding 1,200 closed candles."""
    width = 1200
    alpha = 2. / (period + 1)
    weights = np.r_[np.full(period, (1. - alpha) ** (width - period) / period),
                    alpha * (1. - alpha) ** np.arange(width - period - 1, -1, -1)]
    values = np.convolve(candles.to_numpy(), weights[::-1], mode="valid")
    padded = np.r_[np.full(width - 1, np.nan), values]
    return pd.Series(padded, index=candles.index).shift()


def signal_vectors(candles):
    opened = pd.to_datetime(candles["time"], unit="s", utc=True)
    bars = pd.DataFrame({key: candles[key] for key in ("open", "high", "low", "close", "spread")}, index=opened)
    previous_close = bars.close.shift()
    true_range = pd.concat(
        (bars.high - bars.low, (bars.high - previous_close).abs(), (bars.low - previous_close).abs()),
        axis=1,
    ).max(axis=1)
    seed = float(true_range.iloc[:14].mean())
    atr = true_range.copy()
    atr.iloc[:13] = np.nan
    atr.iloc[13] = seed
    atr = atr.ewm(alpha=1 / 14, adjust=False).mean()

    day = opened.normalize()
    bar_number = bars.groupby(day).cumcount()
    elapsed = (opened - day) // pd.Timedelta(minutes=15)
    midnight_open = bars.open.where(elapsed == 0).groupby(day).transform("first")
    adjacent = opened.to_series().diff().eq(pd.Timedelta(minutes=15))
    local = opened.tz_convert("America/New_York")
    us_entry = (local.hour == 9) & (local.minute == 45)
    opening_atr = atr.shift(2)
    opening_displacement = bars.open.shift() - midnight_open
    opening_confirmation = bars.close.shift() - bars.open.shift()
    opening_valid = (
        us_entry & adjacent & bar_number.eq(elapsed) & midnight_open.notna()
        & opening_displacement.abs().ge(2 * opening_atr)
        & (-np.sign(opening_displacement) * opening_confirmation).ge(.5 * opening_atr)
    )
    opening_side = -np.sign(opening_displacement).where(opening_valid, 0.)

    impulse_atr = atr.shift(3)
    impulse_close = bars.close.shift(2)
    impulse_open = bars.open.shift(2)
    impulse = impulse_close - impulse_open
    direction = np.sign(impulse)
    midpoint = (impulse_open + impulse_close) / 2.
    touched = ((impulse > 0) & bars.low.shift().le(midpoint)) | ((impulse < 0) & bars.high.shift().ge(midpoint))
    impulse_valid = (
        adjacent & adjacent.shift(fill_value=False) & impulse.abs().ge(2 * impulse_atr) & touched
        & (direction * (bars.close.shift() - midpoint)).gt(0.)
        & (direction * (impulse_close - bars.close.shift())).gt(0.)
    )
    impulse_side = direction.where(impulse_valid, 0.)

    valid_history = np.arange(len(bars)) >= 1200
    pivot_low = confirmed_levels(bars.low, np.min)
    pivot_high = confirmed_levels(bars.high, np.max)
    sweep_atr = atr.shift()
    trigger_close, trigger_open = bars.close.shift(), bars.open.shift()
    buy_sweep = adjacent & bars.low.shift().lt(pivot_low) & trigger_close.gt(pivot_low) & trigger_close.gt(trigger_open)
    sell_sweep = adjacent & bars.high.shift().gt(pivot_high) & trigger_close.lt(pivot_high) & trigger_close.lt(trigger_open)
    sweep_side = np.select((buy_sweep & ~sell_sweep, sell_sweep & ~buy_sweep), (1, -1), default=0)
    trend = seeded_ema_from_closed(bars.close, 50) - seeded_ema_from_closed(bars.close, 200)
    strong_body = (trigger_close - trigger_open).abs().ge(.25 * sweep_atr)
    filtered_sweep = np.where((sweep_side * trend > 0.) & strong_body, sweep_side, 0)
    sweep_distance = np.where(sweep_side > 0,
                              bars.open + bars.spread * .001 - (bars.low.shift() - .1 * sweep_atr),
                              (bars.high.shift() + .1 * sweep_atr) - bars.open)
    return pd.DataFrame({
        "new_york_reversal_side": opening_side.where(valid_history, 0.).astype("int8"),
        "new_york_reversal_atr": opening_atr,
        "impulse_retest_side": impulse_side.where(valid_history, 0.).astype("int8"),
        "impulse_retest_atr": impulse_atr,
        "confirmed_swing_sweep_side": np.where(valid_history, sweep_side, 0).astype("int8"),
        "confirmed_swing_sweep_atr": sweep_atr,
        "confirmed_swing_sweep_distance": sweep_distance,
        "filtered_swing_sweep_side": np.where(valid_history, filtered_sweep, 0).astype("int8"),
        "filtered_swing_sweep_atr": sweep_atr,
        "filtered_swing_sweep_distance": sweep_distance,
        "opening_spread_points": bars.spread,
    }, index=opened)


def longest_opportunity_gap(index, year):
    """Include the wait from launch and the gap from the last signal to cutoff."""
    start = pd.Timestamp(f"{year}-01-01", tz="UTC")
    end = pd.Timestamp("2026-01-01" if year == 2025 else "2026-11-01", tz="UTC")
    endpoints = np.r_[start.value, index.as_unit("ns").asi8, end.value]
    return float(np.diff(endpoints).max() / pd.Timedelta(days=1).value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int, choices=(2025, 2026))
    args = parser.parse_args()
    vectors = signal_vectors(load_bars(args.year).m15).loc[str(args.year)]
    OUT.mkdir(parents=True, exist_ok=True)
    summary = {}
    for name in ("new_york_reversal", "impulse_retest", "confirmed_swing_sweep", "filtered_swing_sweep"):
        signals = vectors.loc[vectors[f"{name}_side"] != 0,
                              [column for column in vectors if column.startswith(name) or column == "opening_spread_points"]]
        signals.to_csv(OUT / f"{args.year}_{name}_vector.csv", index_label="utc")
        distance = (signals[f"{name}_distance"] if f"{name}_distance" in signals
                    else signals[f"{name}_atr"] * 1.5)
        possible = signals.index[(distance <= 30.) & (signals.opening_spread_points <= 350)]
        summary[name] = {
            "raw_candidates": len(signals),
            "longs": int((signals[f"{name}_side"] > 0).sum()),
            "shorts": int((signals[f"{name}_side"] < 0).sum()),
            "initial_002_size_fits": int((distance <= 15.).sum()),
            "only_001_size_fits": int(((distance > 15.) & (distance <= 30.)).sum()),
            "minimum_size_exceeds_cap": int((distance > 30.).sum()),
            "longest_gap_between_raw_signals_days": longest_opportunity_gap(signals.index, args.year),
            "longest_gap_after_spread_and_size_days": longest_opportunity_gap(possible, args.year),
        }
    (OUT / f"{args.year}_vector_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
