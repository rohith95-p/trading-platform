"""Match December demo fills to the latest strictly earlier captured quote."""

from __future__ import annotations

import argparse
import csv
from functools import lru_cache
import json
import math
from pathlib import Path

import numpy as np

from scripts.december_observer import END, START, SYMBOL
from scripts.validation.mt5_demo_tick_capture import validate_quotes


HOUR_MS = 3_600_000
MAX_AGE_MS = 5_000


def audit(fills_path: Path, quotes_directory: Path) -> dict:
    @lru_cache(maxsize=4)
    def captured(hour_ms: int):
        path = quotes_directory / f"{hour_ms // 1000}.npy"
        if not path.is_file():
            return None
        ticks = np.load(path, mmap_mode="r", allow_pickle=False)
        if len(ticks):
            validate_quotes(ticks, hour_ms, hour_ms + HOUR_MS)
        return ticks

    rows = []
    seen = set()
    with fills_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"ticket", "time_msc", "symbol", "entry", "magic", "type", "price"}
        if missing := required.difference(reader.fieldnames or []):
            raise ValueError(f"Missing deal export fields: {', '.join(sorted(missing))}")
        for deal in reader:
            if deal["symbol"] != SYMBOL or int(deal["magic"]) not in (7320, 7324) or int(deal["entry"]) != 0:
                continue
            ticket, at, side = (int(deal[field]) for field in ("ticket", "time_msc", "type"))
            fill = float(deal["price"])
            if ticket in seen or at <= 0 or side not in (0, 1) or not math.isfinite(fill) or fill <= 0:
                raise ValueError(f"Invalid or repeated entry deal {ticket}")
            seen.add(ticket)
            if not START * 1000 <= at < END * 1000:
                continue
            hour = at // HOUR_MS * HOUR_MS
            row = {"ticket": ticket, "fill_time_ms": at, "magic": int(deal["magic"]),
                   "side": "buy" if side == 0 else "sell", "fill_price": fill}

            for candidate_hour in (hour, hour - HOUR_MS):
                ticks = captured(candidate_hour)
                if ticks is None or not len(ticks):
                    continue
                latest = int(np.searchsorted(ticks["time_msc"], at, side="left")) - 1
                if latest < 0:
                    continue
                quote = ticks[latest]
                age = at - int(quote["time_msc"])
                if age <= MAX_AGE_MS:
                    price = float(quote["ask"] if side == 0 else quote["bid"])
                    row.update(quote_price=price, quote_age_ms=age,
                               adverse_price_difference=round((fill - price) * (1 if side == 0 else -1), 6))
                break
            rows.append(row)

    differences = [row["adverse_price_difference"] for row in rows if "adverse_price_difference" in row]
    return {"entry_deals": len(rows), "matched_quotes": len(differences),
            "median_adverse_usd_per_ounce": float(np.median(differences)) if differences else None,
            "entries": rows,
            "reference": "Latest strictly earlier bid or ask with a maximum age of five seconds. "
                         "This measures the fill versus a captured pre-fill quote. Exact signal-to-fill "
                         "slippage requires the original signal quote."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fills_csv", type=Path, help="UTC MT5 deal export with millisecond times")
    parser.add_argument("quote_directory", type=Path, help="December observer hourly arrays")
    args = parser.parse_args()
    print(json.dumps(audit(args.fills_csv, args.quote_directory), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
