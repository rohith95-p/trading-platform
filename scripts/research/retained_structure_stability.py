"""Diagnose structure fills and build the frozen 2026 retest/fade changes."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.four_atlas_archive import load_bars
from scripts.research.four_atlas_lifecycle import known_news
from scripts.research.retained_native_account import comparable, normalize, read_export
from scripts.research.retained_structure import closed_structure


ATR_EXPANSION_LIMIT = 1.25


def with_regime(bars):
    frame = closed_structure(bars)
    median = frame.prior_atr.rolling(96, min_periods=72).median().shift(1)
    frame["atr_ratio"] = frame.prior_atr.div(median.where(median > 0))
    frame["close"] = bars["close"]
    frame["open"] = bars["open"]
    return frame


def delayed_reentry(frame):
    """Require the candle after the sweep to close farther inside the same range."""
    direction = frame.failed_break.shift(1, fill_value=0)
    previous_close = frame.close.shift(1)
    previous_high, previous_low = frame.prior_high.shift(1), frame.prior_low.shift(1)
    consecutive = frame.index.to_series().diff().eq(900)
    confirmed = (consecutive & frame.close.gt(previous_low) & frame.close.lt(previous_high)
                 & ((frame.close - previous_close) * direction).gt(0)
                 & ((frame.close - frame.open) * direction).gt(0))
    return direction.where(confirmed, 0)


def build_vectors(frame, baseline, year):
    columns = ["retained_magic", "retained_direction", "keep", "retest", "failed_break"]
    retained = baseline.loc[baseline.retained_magic.ne(0), columns[:3]]
    if retained.empty:
        raise ValueError("The frozen vector has no retained entries")
    end_date = "2026-11-01" if year == 2026 else f"{year+1}-01-01"
    first, end = (int(pd.Timestamp(d, tz="UTC").timestamp()) for d in (f"{year}-01-01", end_date))
    index = frame.index
    slots = index % 86400 // 60
    active = ((index >= first) & (index < end) & ((index//86400 + 3) % 7 < 5)
              & (slots >= 435) & (slots <= 990))
    # Retest inputs use the identical V2 schedule whenever the new volatility gate allows.
    retest = frame.retest.where(frame.atr_ratio.le(ATR_EXPANSION_LIMIT), 0)
    new = pd.DataFrame({"retest": retest, "failed_break": delayed_reentry(frame)}).loc[active]
    new = new.loc[new.ne(0).any(axis=1)]
    vectors = retained.join(new, how="outer").sort_index().fillna(0).astype(int)[columns]
    vectors.index.name = "utc_block"
    return vectors


def funded_news_guard(vectors, events_ms):
    """Block a slot if any permitted entry time intersects a known news window."""
    guarded = vectors.copy()
    if not len(events_ms):
        raise ValueError("The funded research calendar must include verified events")
    start = guarded.index.to_numpy(dtype=np.int64) * 1000
    indices = np.searchsorted(events_ms, start - 300_000, side="left")
    next_events = np.r_[events_ms, np.iinfo(np.int64).max][indices]
    retained_risk = next_events <= start + 899_999 + 300_000  # Eligible through the slot.
    new_risk = next_events <= start + 59_999 + 300_000  # First minute only.
    guarded.loc[retained_risk, "keep"] = 0
    guarded.loc[new_risk, ["retest", "failed_break"]] = 0
    return guarded.loc[guarded[["retained_magic", "retest", "failed_break"]].ne(0).any(axis=1)]


def summarize(path, frame, year):
    trades = comparable(normalize(read_export(path)))
    trades = trades.loc[trades.strategy.str.startswith("STRUCTURE")].copy()
    trades = trades.join(frame[["state", "atr_ratio", "range_width_atr"]], on=trades.entry_time_ms//900_000*900)
    trades["side"] = np.where(trades.is_buy, "long", "short")
    trades["volatility"] = np.select(
        [trades.atr_ratio.isna(), trades.atr_ratio.gt(ATR_EXPANSION_LIMIT)],
        ["unavailable", "expanding"], default="ordinary",
    )
    direction = np.where(trades.is_buy, 1, -1)
    trades["alignment"] = np.select(
        [trades.state.isna() | trades.state.eq(0), direction * trades.state > 0],
        ["unavailable", "aligned"], default="opposed",
    )
    trades["session"] = pd.cut(trades.entry_time_ms//3_600_000 % 24, [6, 9, 13, 16],
                               labels=["07-09 UTC", "10-13 UTC", "14-16 UTC"])
    clock = pd.to_datetime(trades.entry_time_ms, unit="ms", utc=True)
    common = clock.ge(f"{year}-05-26") & clock.lt(f"{year}-11-01")
    groups = []
    for window, subset in (("full funded", trades), ("May 26 to Oct 31", trades.loc[common])):
        for field in ("side", "session", "alignment", "volatility", "exit_reason"):
            stats = subset.groupby(["strategy", field], observed=True).net_pl.agg(trades="size", net="sum")
            stats.index.names = ["strategy", "bucket"]
            groups.append(stats.reset_index().assign(year=year, window=window, dimension=field))
    return pd.concat(groups, ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior-run", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    diagnostics = []
    news = known_news()
    for year in (2025, 2026):
        frame = with_regime(load_bars(year).m15)
        deals = args.prior_run / f"RetainedStructureResearch_{year}_portfolio_funded_combined_mask5_phase_split_StructureV2_deals.csv"
        diagnostics.append(summarize(deals, frame, year))
        baseline = pd.read_csv(args.prior_run / f"RetainedStructure_{year}_V2.csv", index_col="utc_block")
        vectors = build_vectors(frame, baseline, year)
        books = ("AI", "Original", "RetestOnly", "ConfirmedFadeOnly") if year == 2026 else ("ConfirmedFadeOnly",)
        for book in books:
            copy = vectors.copy()
            if book == "Original":
                copy["keep"] = copy.retained_magic.ne(0).astype(int)
            elif book == "RetestOnly":
                copy["failed_break"] = 0
            elif book == "ConfirmedFadeOnly":
                copy["retest"] = 0
            copy = copy.loc[copy[["retained_magic", "retest", "failed_break"]].ne(0).any(axis=1)]
            path = args.output_dir / f"RetainedStructure_{year}_V3_{book}.csv"
            path.write_text(copy.to_csv(lineterminator="\n").rstrip("\n"), encoding="ascii", newline="\n")
            guarded = funded_news_guard(copy, news)
            path = args.output_dir / f"RetainedStructure_{year}_V3_{book}NewsGuard.csv"
            path.write_text(guarded.to_csv(lineterminator="\n").rstrip("\n"), encoding="ascii", newline="\n")
        print(year, "setups", {leg: int(vectors[leg].ne(0).sum()) for leg in ("retest", "failed_break")})
    pd.concat(diagnostics, ignore_index=True).to_csv(args.output_dir / "fill_diagnostics.csv", index=False)


if __name__ == "__main__":
    main()
