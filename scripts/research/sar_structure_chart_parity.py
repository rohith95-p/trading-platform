"""Independent SAR entry and market-structure filter for chart parity checks."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.compression_vwap_vectors import seeded_average


def parabolic_sar(high, low, close):
    """Wilder SAR with a direction change tested before the prior-bar clamp."""
    sar = np.full(len(close), np.nan)
    side = np.zeros(len(close), dtype=np.int8)
    side[1] = 1 if close[1] > close[0] else -1
    sar[1] = low[0] if side[1] > 0 else high[0]
    extreme = high[1] if side[1] > 0 else low[1]
    acceleration = .02
    for i in range(2, len(close)):
        direction = side[i - 1]
        projected = sar[i - 1] + acceleration * (extreme - sar[i - 1])
        if direction > 0 and low[i] < projected:
            side[i], sar[i] = -1, max(high[i], extreme)
            extreme, acceleration = low[i], .02
        elif direction < 0 and high[i] > projected:
            side[i], sar[i] = 1, min(low[i], extreme)
            extreme, acceleration = high[i], .02
        else:
            side[i], sar[i] = direction, projected
            if direction > 0 and high[i] > extreme:
                extreme = high[i]
                acceleration = min(.20, acceleration + .02)
            if direction < 0 and low[i] < extreme:
                extreme = low[i]
                acceleration = min(.20, acceleration + .02)
        if side[i] > 0:
            sar[i] = min(sar[i], low[i - 1], low[i - 2])
        else:
            sar[i] = max(sar[i], high[i - 1], high[i - 2])
    return sar, side


def directional_strength(bars):
    previous = bars.close.shift()
    true_range = pd.concat(
        (bars.high - bars.low, (bars.high - previous).abs(), (bars.low - previous).abs()), axis=1,
    ).max(axis=1)
    up, down = bars.high.diff(), -bars.low.diff()
    plus = up.where(up.gt(down) & up.gt(0), 0.)
    minus = down.where(down.gt(up) & down.gt(0), 0.)
    atr = seeded_average(true_range, 14, 1 / 14)
    plus_di = seeded_average(plus, 14, 1 / 14) / atr.where(atr > 0.)
    minus_di = seeded_average(minus, 14, 1 / 14) / atr.where(atr > 0.)
    total = plus_di + minus_di
    dx = (100. * (plus_di - minus_di).abs() / total.where(total > 0.)).where(total.ne(0), 0.).dropna()
    adx = seeded_average(dx, 14, 1 / 14).reindex(bars.index)
    return adx


def confirmed_level(series, reduction, length):
    windows = np.lib.stride_tricks.sliding_window_view(series.to_numpy(), 2 * length + 1)
    extremes = reduction(windows, axis=1)
    unique = np.count_nonzero(windows == extremes[:, None], axis=1) == 1
    pivots = np.where(unique & (windows[:, length] == extremes), extremes, np.nan)
    return pd.Series(np.r_[np.full(2 * length, np.nan), pivots], index=series.index).ffill().shift()


def reconstruct(bars, pivot_length=10):
    if len(bars) < 1201:
        raise ValueError("At least 1,200 closed candles are required before the first comparison bar")
    if not bars.index.is_monotonic_increasing or not bars.index.is_unique:
        raise ValueError("Candles must have unique increasing UTC times")
    prices = bars[["open", "high", "low", "close"]]
    if (not np.isfinite(prices).all().all() or prices.le(0).any().any()
            or bars.high.lt(prices.max(axis=1)).any() or bars.low.gt(prices.min(axis=1)).any()):
        raise ValueError("Invalid OHLC data")
    sar, side = parabolic_sar(*(bars[key].to_numpy() for key in ("high", "low", "close")))
    ema = seeded_average(bars.close, 200, 2 / 201)
    adx = directional_strength(bars)
    psar_side = pd.Series(side, index=bars.index)
    flip = psar_side.ne(psar_side.shift()) & psar_side.shift().ne(0)
    sar_entry = psar_side.where(flip & adx.ge(20) & ((bars.close - ema) * psar_side > 0), 0)
    swing_high = confirmed_level(bars.high, np.max, pivot_length)
    swing_low = confirmed_level(bars.low, np.min, pivot_length)
    up = bars.close.gt(swing_high) & bars.close.shift().le(swing_high)
    down = bars.close.lt(swing_low) & bars.close.shift().ge(swing_low)
    changes = np.select((up & ~down, down & ~up), (1., -1.), default=np.nan)
    structure = pd.Series(changes, index=bars.index).ffill().fillna(0).astype("int8")
    return pd.DataFrame({
        "close": bars.close,
        "sar": sar,
        "sar_state": psar_side,
        "ema200": ema,
        "adx14": adx,
        "market_structure": structure,
        "sar_entry": sar_entry,
        "combined_entry": sar_entry.where(sar_entry.eq(structure), 0),
    }, index=bars.index).iloc[1200:]


def indexed_csv(path):
    frame = pd.read_csv(path)
    frame.columns = frame.columns.str.strip().str.lower()
    raw = frame.pop("time")
    units = {"unit": "s"} if pd.api.types.is_numeric_dtype(raw) else {}
    frame.index = pd.to_datetime(raw, utc=True, errors="raise", **units)
    frame.index.name = "time"
    return frame


def compare_reference(signals, reference):
    if not reference.index.is_unique:
        raise ValueError("Reference timestamps must be unique")
    joined = signals[["sar_entry", "combined_entry"]].join(
        reference[["reference_sar_entry", "reference_structure"]], how="inner",
    )
    if not joined[["reference_sar_entry", "reference_structure"]].isin((-1, 0, 1)).all().all():
        raise ValueError("Reference markers and structure must be explicit -1, 0, or 1")
    joined["reference_combined"] = joined.reference_sar_entry.where(
        joined.reference_sar_entry.eq(joined.reference_structure), 0,
    )
    result = {"compared_bars": len(joined), "unobserved_bars": len(signals) - len(joined),
              "reference_bars_missing_input": len(reference) - len(joined)}
    for name, expected in (("sar_entry", "reference_sar_entry"), ("combined_entry", "reference_combined")):
        actual, truth = joined[name], joined[expected]
        matches = int((actual.ne(0) & actual.eq(truth)).sum())
        reference_entries = int(truth.ne(0).sum())
        candidate_entries = int(actual.ne(0).sum())
        result[name] = {
            "matching_entries": matches,
            "reference_entries": reference_entries,
            "candidate_entries": candidate_entries,
            "missing": int((actual.eq(0) & truth.ne(0)).sum()),
            "extra": int((actual.ne(0) & truth.eq(0)).sum()),
            "flipped": int((actual.ne(0) & truth.ne(0) & actual.ne(truth)).sum()),
            "reference_match_rate": matches / reference_entries if reference_entries else None,
            "candidate_match_rate": matches / candidate_entries if candidate_entries else None,
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candles", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--feed", required=True, choices=("oanda_tradingview", "exness_diagnostic"))
    parser.add_argument("--closed-through", required=True, help="UTC timestamp when the last included M15 candle closed")
    parser.add_argument("--start", default="2026-11-23T00:00:00Z", help="First eligible candle time, inclusive")
    parser.add_argument("--end", default="2026-11-28T00:00:00Z", help="Last eligible candle time, exclusive")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    bars = indexed_csv(args.candles)
    cutoff = pd.Timestamp(args.closed_through).tz_convert("UTC")
    start = pd.Timestamp(args.start).tz_convert("UTC")
    end = pd.Timestamp(args.end).tz_convert("UTC")
    if start >= end:
        parser.error("--start must precede --end")
    if int((bars.index < start).sum()) < 1200:
        parser.error("The requested window requires at least 1,200 preceding M15 warm-up bars")
    frame = reconstruct(bars.loc[bars.index + pd.Timedelta(minutes=15) <= cutoff])
    period = frame.loc[(frame.index >= start) & (frame.index < end)]
    if period.empty:
        raise ValueError("No warmed-up bars in the comparison window")
    facts = {"feed": args.feed, "requested_start": str(start), "requested_end": str(end),
             "first_bar": str(period.index[0]), "last_bar": str(period.index[-1]),
             "bars": len(period), "sar_entries": int(period.sar_entry.ne(0).sum()),
             "combined_entries": int(period.combined_entry.ne(0).sum()), "parity_verified": False}
    if args.reference:
        ref = indexed_csv(args.reference)
        comparison = compare_reference(period, ref.loc[(ref.index >= start) & (ref.index < end)])
        facts["comparison"] = comparison
        facts["parity_verified"] = (
            args.feed == "oanda_tradingview" and comparison["unobserved_bars"] == 0
            and comparison["reference_bars_missing_input"] == 0
            and all(comparison[leg]["missing"] == comparison[leg]["extra"] == comparison[leg]["flipped"] == 0
                    for leg in ("sar_entry", "combined_entry"))
        )
    if args.output:
        period.to_csv(args.output)
    print(json.dumps(facts, indent=2))


if __name__ == "__main__":
    main()
