"""Freeze causal XAUUSD compression and VWAP signals for native MT5 replay."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.four_atlas_archive import load_bars
from scripts.research.gold_tape_signal_vectors import longest_opportunity_gap


OUT = Path("research/results/compression_vwap_atlas_2026-11-28")


def seeded_average(series, period, alpha):
    seeded = series.copy()
    seeded.iloc[:period - 1] = np.nan
    seeded.iloc[period - 1] = series.iloc[:period].mean()
    return seeded.ewm(alpha=alpha, adjust=False).mean()


def signals_for(candles):
    index = pd.to_datetime(candles["time"], unit="s", utc=True)
    bars = pd.DataFrame({name: candles[name] for name in ("high", "low", "close", "spread", "tick_volume")}, index=index)
    change = bars.close.shift()
    true_range = pd.concat(
        (bars.high - bars.low, (bars.high - change).abs(), (bars.low - change).abs()), axis=1
    ).max(axis=1)
    atr14 = seeded_average(true_range, 14, 1 / 14)
    atr20 = seeded_average(true_range, 20, 1 / 20)
    mean20 = bars.close.rolling(20).mean()
    std20 = bars.close.rolling(20).std(ddof=0)
    ema20 = seeded_average(bars.close, 20, 2 / 21)
    squeezed = (mean20 - 2 * std20 > ema20 - 1.5 * atr20) & (mean20 + 2 * std20 < ema20 + 1.5 * atr20)
    released = ~squeezed & squeezed.shift(fill_value=False).rolling(8).sum().ge(3)
    top = bars.high.shift().rolling(12).max()
    bottom = bars.low.shift().rolling(12).min()
    up_level = top.where(released & bars.close.gt(top)).shift()
    down_level = bottom.where(released & bars.close.lt(bottom)).shift()

    day = index.normalize()
    morning_anchor = index.to_series().groupby(day).transform("first").eq(day)
    typical = (bars.high + bars.low + bars.close) / 3.
    weight = bars.tick_volume.astype(float)
    vwap = (typical * weight).groupby(day).cumsum() / weight.groupby(day).cumsum().where(lambda value: value > 0)
    up = morning_anchor & ((bars.low - up_level).abs() <= .25 * atr14) & bars.close.gt(up_level) & bars.close.gt(vwap)
    down = morning_anchor & ((bars.high - down_level).abs() <= .25 * atr14) & bars.close.lt(down_level) & bars.close.lt(vwap)
    side = pd.Series(np.select((up & ~down, down & ~up), (1, -1), default=0), index=index).shift(fill_value=0)

    closed = index.to_series().diff(14).eq(pd.Timedelta(minutes=210))
    same_day = pd.Series(day, index=index).diff().eq(pd.Timedelta(0))
    entry_hours = (index.hour >= 7) & (index.hour < 17)
    side = side.where(closed & same_day & entry_hours & (np.arange(len(bars)) >= 1200), 0)
    return pd.DataFrame({
        "entry_time": candles["time"],
        "direction": side,
        "atr": atr14.shift(),
        "trigger_high": bars.high.shift(),
        "trigger_low": bars.low.shift(),
        "trigger_close": bars.close.shift(),
        "entry_bid": candles["open"],
        "entry_spread": bars.spread * .001,
    }, index=index)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int, choices=(2025, 2026))
    args = parser.parse_args()
    year = args.year
    frame = signals_for(load_bars(year).m15).loc[str(year)]
    chosen = frame.loc[frame.direction != 0].copy()
    columns = ["entry_time", "direction", "atr", "trigger_high", "trigger_low", "trigger_close"]
    OUT.mkdir(parents=True, exist_ok=True)
    chosen.to_csv(OUT / f"signals_{year}.csv", index=False, columns=columns, float_format="%.9f")
    sl_distance = np.where(chosen.direction > 0,
                           chosen.entry_bid + chosen.entry_spread - chosen.trigger_low + .001,
                           chosen.trigger_high + .001 - chosen.entry_bid)
    distance = np.maximum(chosen.atr, sl_distance)
    executable_proxy = (distance <= 30.) & (chosen.entry_spread <= .35)
    facts = {
        "raw_signals": len(chosen),
        "buy": int((chosen.direction > 0).sum()),
        "sell": int((chosen.direction < 0).sum()),
        "executable_proxy": int(executable_proxy.sum()),
        "raw_max_gap_days": longest_opportunity_gap(chosen.index, year),
        "proxy_max_gap_days": longest_opportunity_gap(chosen.index[executable_proxy], year),
    }
    (OUT / f"signals_{year}_summary.json").write_text(json.dumps(facts, indent=2), encoding="utf-8")
    print(year, json.dumps(facts))


if __name__ == "__main__":
    main()
