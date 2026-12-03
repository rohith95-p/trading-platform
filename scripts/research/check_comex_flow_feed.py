"""Check signed-trade coverage for one dated COMEX contract before a replay."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from pathlib import Path
from typing import TextIO

import pandas as pd


NEEDED_FIELDS = {"ts_event", "ts_recv", "instrument_id", "side", "size"}


def check_feed(stream: TextIO, instrument_id: int) -> dict:
    header = csv.reader(stream)
    missing = NEEDED_FIELDS.difference(next(header, []))
    if missing:
        raise ValueError(f"Missing COMEX trade fields: {', '.join(sorted(missing))}")
    stream.seek(0)

    windows: dict[str, dict[str, int]] = {}
    for rows in pd.read_csv(stream, usecols=sorted(NEEDED_FIELDS), dtype=str, chunksize=100_000):
        rows = rows.loc[rows.instrument_id.eq(str(instrument_id))]
        if rows.empty:
            continue
        event = rows.ts_event
        receive = rows.ts_recv
        if event.str.fullmatch(r"\d{19}").all() and receive.str.fullmatch(r"\d{19}").all():
            event = pd.to_datetime(event.astype("int64"), unit="ns", utc=True)
            receive = pd.to_datetime(receive.astype("int64"), unit="ns", utc=True)
        else:
            if not (event.str.contains(r"(?:Z|[+-]\d\d:\d\d)$", regex=True, na=False).all()
                    and receive.str.contains(r"(?:Z|[+-]\d\d:\d\d)$", regex=True, na=False).all()):
                raise ValueError("Trade and receive timestamps need explicit timezones or nanosecond epochs")
            event = pd.to_datetime(event, utc=True, format="ISO8601")
            receive = pd.to_datetime(receive, utc=True, format="ISO8601")

        if not rows["size"].str.fullmatch(r"[1-9]\d*", na=False).all():
            raise ValueError("Trade sizes must be positive integer contract counts")
        side = rows.side.fillna("N")
        if not side.isin(("A", "B", "N")).all():
            raise ValueError("Expected Databento aggressor codes A, B, or N")

        london = event.dt.tz_convert("Europe/London")
        minutes = london.dt.hour * 60 + london.dt.minute
        in_window = london.dt.weekday.lt(5) & minutes.ge(840) & minutes.lt(870)
        # Verify the trade was available by the decision time in the frozen research rule.
        decision_time = (london.dt.normalize().dt.tz_localize(None) + pd.Timedelta(hours=14, minutes=31))
        decision_time = decision_time.dt.tz_localize("Europe/London").dt.tz_convert("UTC")
        scope = pd.DataFrame({"day": london.dt.strftime("%Y-%m-%d"), "side": side,
                              "size": rows["size"].astype("int64"), "late": receive.gt(decision_time)})
        for day, group in scope.loc[in_window].groupby("day", sort=False):
            counts = windows.setdefault(day, {"buyer_contracts": 0, "seller_contracts": 0,
                                              "unclassified_contracts": 0, "late_contracts": 0})
            for code, label in (("B", "buyer"), ("A", "seller"), ("N", "unclassified")):
                counts[f"{label}_contracts"] += int(group.loc[group.side.eq(code), "size"].sum())
            counts["late_contracts"] += int(group.loc[group.late, "size"].sum())

    checked = []
    for day, counts in sorted(windows.items()):
        buyers, sellers = counts["buyer_contracts"], counts["seller_contracts"]
        known = buyers + sellers
        total = known + counts["unclassified_contracts"]
        checked.append({"london_date": day, **counts, "classified_share": known / total,
                        "signed_imbalance": (buyers - sellers) / known if known else None,
                        "passes_side_and_delay_checks": 100 * known >= 95 * total and counts["late_contracts"] == 0})
    return {"instrument_id": instrument_id, "observed_windows": len(checked),
            "windows_passing_side_and_delay_checks": sum(row["passes_side_and_delay_checks"] for row in checked),
            "window_details": checked,
            "limitations": "Verify outright contract identity, prior-session roll, source coverage, "
                           "and corrections before using these observations in the frozen replay."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="Databento trades CSV or gzipped CSV")
    parser.add_argument("instrument_id", type=int, help="Verified dated outright GC contract ID")
    args = parser.parse_args()
    opener = gzip.open if args.csv.suffix == ".gz" else open
    with opener(args.csv, "rt", encoding="utf-8-sig", newline="") as stream:
        print(json.dumps(check_feed(stream, args.instrument_id), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
