"""Generate causal entry and exit instructions for the native MT5 research tester."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from pandas.tseries.holiday import (
    AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday,
)

from scripts.research.compression_vwap_vectors import seeded_average
from scripts.research.four_atlas_archive import load_bars
from scripts.research.sar_structure_chart_parity import reconstruct


SETUPS = ("matrix", "matrix14", "matrix15atr", "sar", "combined", "matrixcalendar")
YEARS = (2020, 2023, 2024, 2025, 2026)


def holiday_dates(index):
    """Whole-day research guard for scheduled holidays and early-session risks."""
    start = index.min().tz_convert(None).normalize()
    end = index.max().tz_convert(None).normalize()
    calendar = AbstractHolidayCalendar(rules=[
        Holiday("New Year", month=1, day=1, observance=nearest_workday),
        USMartinLutherKingJr, USPresidentsDay, GoodFriday, USMemorialDay,
        Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
        Holiday("Independence Day", month=7, day=4, observance=nearest_workday),
        USLaborDay, USThanksgivingDay,
        Holiday("Christmas", month=12, day=25, observance=nearest_workday),
        *(Holiday(f"Early session {month}-{day}", month=month, day=day)
          for month, day in ((7, 3), (12, 24), (12, 26), (12, 31))),
    ])
    after_thanksgiving = (USThanksgivingDay.dates(start - pd.Timedelta(days=1), end)
                          + pd.Timedelta(days=1))
    return calendar.holidays(start, end).union(after_thanksgiving).tz_localize("UTC")


def build_vectors(candles, setup):
    bars = pd.DataFrame(candles)
    bars.index = pd.to_datetime(bars.pop("time"), unit="s", utc=True)
    inputs = reconstruct(bars, pivot_length=14 if setup == "matrix14" else 10)
    previous_close = bars.close.shift()
    true_range = pd.concat(
        (bars.high - bars.low, (bars.high - previous_close).abs(), (bars.low - previous_close).abs()),
        axis=1,
    ).max(axis=1)
    atr = seeded_average(true_range, 14, 1 / 14).reindex(inputs.index)
    structure = inputs.market_structure
    changed = structure.ne(structure.shift(fill_value=0))
    regime = changed.cumsum()
    bullish = (bars.high.reindex(inputs.index) - 4 * atr).groupby(regime).cummax()
    bearish = (bars.low.reindex(inputs.index) + 4 * atr).groupby(regime).cummin()
    long_ok = structure.eq(1) & inputs.close.gt(bullish)
    short_ok = structure.eq(-1) & inputs.close.lt(bearish)
    if setup == "sar":
        entry = inputs.sar_entry
        close_long, close_short = inputs.sar_state.eq(-1), inputs.sar_state.eq(1)
    else:
        entry = inputs.combined_entry if setup == "combined" else structure.where(changed, 0)
        entry = entry.where((entry.eq(1) & long_ok) | (entry.eq(-1) & short_ok), 0)
        close_long, close_short = ~long_ok, ~short_ok
        if setup == "combined":
            close_long |= inputs.sar_state.eq(-1)
            close_short |= inputs.sar_state.eq(1)
    exit_mask = close_long.astype("int8") + 2 * close_short.astype("int8")
    rows = pd.DataFrame({
        "entry_time": inputs.index.as_unit("s").asi8 + 900,
        "direction": entry,
        "atr": atr,
        "trigger_high": bars.high,
        "trigger_low": bars.low,
        "trigger_close": bars.close,
        "exit_mask": exit_mask,
    }, index=inputs.index)
    eligible_hour = (rows.index.hour * 60 + rows.index.minute + 15) <= 20 * 60 + 30
    rows.loc[~eligible_hour | (rows.index.dayofweek >= 5), "direction"] = 0
    next_open = pd.to_datetime(rows.entry_time, unit="s", utc=True)
    if setup == "matrixcalendar":
        rows.loc[next_open.dt.normalize().isin(holiday_dates(bars.index)), "direction"] = 0
    return rows.loc[next_open.isin(bars.index) & rows.atr.gt(0) & (
        rows.direction.ne(0) | rows.exit_mask.ne(0)
    )]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int, choices=YEARS)
    parser.add_argument("output", type=Path)
    parser.add_argument("--setup", nargs="+", choices=SETUPS, default=SETUPS)
    args = parser.parse_args()
    archive = load_bars(args.year).m15
    args.output.mkdir(exist_ok=True, parents=True)
    for setup in args.setup:
        scheduled = build_vectors(archive, setup)
        start = pd.Timestamp(f"{args.year}-01-01", tz="UTC").timestamp()
        scheduled = scheduled.loc[scheduled.entry_time >= start]
        scheduled.to_csv(args.output / f"SarStructure_{args.year}_{setup}.csv", index=False, float_format="%.9f")
        print(json.dumps({"year": args.year, "setup": setup, "rows": len(scheduled),
                          "longs": int(scheduled.direction.eq(1).sum()),
                          "shorts": int(scheduled.direction.eq(-1).sum())}), flush=True)


if __name__ == "__main__":
    main()
