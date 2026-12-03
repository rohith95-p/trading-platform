"""Report the December demo EA's status and booked MT5 fills to Telegram."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time

import psutil
from dotenv import load_dotenv

from scripts.december_observer import END, START, SYMBOL
from scripts.demo_preflight import ReadOnlyTerminal
from src.core.alerts import Alert, CRITICAL, INFO, IST, TRADE, WARN, ist_stamp, notify_telegram, telegram_chat_accessible


STRATEGIES = {7320: "Asian Range Filtered", 7324: "London Momentum Tight"}
EA_STATUS = "UltraCore_December2026_status.csv"
ATTEMPT_EVENTS = "UltraCore_AccessNov21_26_attempts.csv"
BREACHES = {
    "daily_loss_breach": "Daily equity loss limit",
    "trailing_equity_breach": "Trailing equity loss limit",
    "inactivity_breach": "30-day inactivity limit",
}
STATES = {
    "waiting_for_start": (INFO, "Waiting for the scheduled start"),
    "awaiting_market": (INFO, "Evaluation started. Waiting for the XAUUSD market to open."),
    "active": (INFO, "Evaluation active"),
    "evaluation_passed": (INFO, "Evaluation target reached. New entries stopped."),
    "window_complete": (INFO, "Evaluation entry window closed"),
    "after_window": (INFO, "Evaluation entry window closed"),
    "daily_loss_breach": (CRITICAL, "Daily equity loss limit breached"),
    "trailing_equity_breach": (CRITICAL, "Trailing equity loss limit breached"),
    "inactivity_breach": (CRITICAL, "30-day inactivity limit breached"),
    "midnight_equity_unverified": (CRITICAL, "Midnight equity unverified. Entries blocked."),
    "pending_orders_refused": (CRITICAL, "Unexpected pending orders. Entries blocked."),
    "foreign_position_refused": (CRITICAL, "Unexpected position. Entries blocked."),
    "restart_reconciliation_required": (CRITICAL, "EA restarted. Account reconciliation required."),
    "initial_account_state_unverified": (CRITICAL, "Evaluation start could not be verified. Entries blocked."),
    "run_identity_persistence_failed": (CRITICAL, "EA run identity could not be saved. Entries blocked."),
    "exposure_during_connection_loss": (CRITICAL, "Connection lost with exposure. Entries blocked."),
    "account_identity_refused": (CRITICAL, "Expected demo account could not be verified"),
    "terminal_unavailable": (WARN, "MT5 terminal unavailable"),
    "ea_status_unavailable": (WARN, "EA status missing or stale"),
    "ea_start_unconfirmed": (WARN, "EA start has not been confirmed"),
    "trade_permission_disabled": (WARN, "MT5 automated trading permission is off"),
    "deal_history_unavailable": (WARN, "MT5 deal history unavailable"),
}


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def read_ea_status(terminal, now):
    path = Path(terminal.commondata_path) / "Files" / EA_STATUS
    try:
        lines = path.read_text(encoding="ascii").splitlines()
        stamp, state, balance, peak, anchor, count, *rest = next(csv.reader(lines))
        wrote_at = datetime.strptime(stamp, "%Y.%m.%d %H:%M:%S").replace(tzinfo=timezone.utc)
        if (state in STATES and -5 <= (now - wrote_at).total_seconds() <= 120
                and all(math.isfinite(float(value)) for value in (balance, peak, anchor))
                and int(count) >= 0 and (not rest or len(rest) == 1 and int(rest[0]) >= 0)):
            return state, (balance, peak, anchor, count, *rest)
    except (OSError, ValueError, StopIteration):
        pass
    return "ea_status_unavailable", None


def read_attempt_events(terminal):
    path = Path(terminal.commondata_path) / "Files" / ATTEMPT_EVENTS
    try:
        with path.open(encoding="ascii", newline="") as stream:
            rows = []
            for row in csv.reader(stream):
                try:
                    stamp, number, event, balance, equity, floor, count, started = row
                    if (START <= int(started) <= int(stamp) < END and int(number) > 0 and int(count) >= 0
                            and (event in BREACHES or event in {"started", "retry_started"})
                            and all(math.isfinite(float(value)) for value in (balance, equity, floor))):
                        rows.append(row)
                except ValueError:
                    # A concurrent append may have exposed a partial final row.
                    continue
            return rows
    except (OSError, UnicodeError):
        return []


def snapshot(api, now, login, server):
    terminal, account = api.terminal_info(), api.account_info()
    if not terminal or not terminal.connected or not account:
        return "terminal_unavailable", None, [], []
    if (account.trade_mode, account.login, account.server) != (0, login, server):
        return "account_identity_refused", None, [], []
    state, stats = read_ea_status(terminal, now)
    ts = int(now.timestamp())
    if ts < START:
        return state, stats, [], []
    deals = api.history_deals_get(START, ts + 1)
    if state in {"waiting_for_start", "awaiting_market", "active"}:
        if ts >= END:
            state = "after_window"
        elif state == "waiting_for_start" and ts >= START + 120:
            state = "ea_start_unconfirmed"
        elif not (terminal.trade_allowed and account.trade_allowed and account.trade_expert):
            state = "trade_permission_disabled"
        elif deals is None:
            state = "deal_history_unavailable"
    return state, stats, deals or [], read_attempt_events(terminal)


def trade_stamp(when):
    return when.astimezone(IST).strftime("%d %b %Y %H:%M:%S IST")


def atlas_fill_status(state):
    if state == "active":
        return "Atlas demo check at poll: Active, no monitored breach reported"
    if state in BREACHES:
        return f"Atlas demo check at poll: Breached — {BREACHES[state]}"
    if state == "evaluation_passed":
        return "Atlas demo check at poll: Evaluation passed"
    detail = STATES[state][1] if state in STATES else "Status unavailable"
    return f"Atlas demo check at poll: {detail}"


def fill_alert(strategy, side, lots, price, entry_time, pnl, state, exit_time=None):
    action = "Entry filled" if exit_time is None else "Exit filled"
    lines = [f"Strategy: {strategy}", f"Direction: {side}", f"Fill size: {lots:.2f} lots",
             f"Fill price: {price:.3f}", f"Entry time: {entry_time}"]
    if exit_time is not None:
        lines.append(f"Exit time: {exit_time}")
    lines.extend((pnl, atlas_fill_status(state)))
    return Alert(f"XAUUSD demo · {action}", lines, TRADE)


def fill_messages(deals, *, state=None, positions=None, checked_at=None):
    """Include only positions opened by the two December strategies."""
    ordered = sorted(
        (d for d in deals if d.symbol == SYMBOL and d.time_msc >= START * 1000 and d.type in (0, 1)),
        key=lambda d: (d.time_msc, d.ticket),
    )
    entries = {d.position_id: d for d in reversed(ordered)
               if d.entry == 0 and d.magic in STRATEGIES and d.time_msc < END * 1000}
    open_by_id = {p.identifier: p for p in positions or ()}
    booked_by_id = {}
    for d in ordered:
        entry = entries.get(d.position_id)
        if entry is None or d.entry not in (0, 1, 3):
            continue
        if d.entry == 0 and d.magic != entry.magic:
            continue
        side = "Buy" if entry.type == 0 else "Sell"
        cash = d.profit + d.commission + d.swap + d.fee
        booked = booked_by_id.get(d.position_id, 0.0) + cash
        booked_by_id[d.position_id] = booked
        entry_time = trade_stamp(datetime.fromtimestamp(entry.time_msc / 1000, tz=timezone.utc))
        exit_time = None
        if d.entry == 0:
            opened = open_by_id.get(d.position_id)
            floating = opened.profit + opened.swap if opened is not None else None
            if floating is not None and math.isfinite(floating) and checked_at is not None:
                pnl = f"Floating P&L at {trade_stamp(checked_at)}: ${floating:+.2f}"
            elif positions is not None and opened is None:
                pnl = "Floating P&L: Position was already closed when checked"
            else:
                pnl = "Floating P&L: Unavailable"
        else:
            exit_time = trade_stamp(datetime.fromtimestamp(d.time_msc / 1000, tz=timezone.utc))
            pnl = f"Net booked trade P&L through this exit: ${booked:+.2f}"
        yield str(d.ticket), fill_alert(STRATEGIES[entry.magic], side, d.volume, d.price,
                                        entry_time, pnl, state, exit_time)


def status_alert(state, stats, now):
    severity, title = STATES[state]
    lines = [title, ist_stamp(now)]
    if stats:
        balance, peak, anchor, count, *attempt = stats
        if attempt:
            lines.append(f"Evaluation attempt #{attempt[0]}")
        lines.extend((f"Virtual balance: ${balance}", "Evaluation target: $5,150.00",
                      f"Equity peak: ${peak}", f"UTC daily anchor: ${anchor}",
                      f"Open positions: {count}"))
    if state == "evaluation_passed":
        lines.append("Funded and payout checks are separate.")
    if state == "awaiting_market":
        lines.append("Demo evaluation runs 21 Nov through 15 Dec 2026 IST.")
    if state in BREACHES:
        lines.append("New entries stopped. A fresh demo attempt requires a flat, verified account.")
    return Alert("XAUUSD demo · Atlas Access", lines, severity)


def attempt_alert(row):
    stamp, number, event, balance, equity, floor, count, _ = row
    date = ist_stamp(datetime.fromtimestamp(int(stamp), timezone.utc))
    if event == "retry_started":
        return Alert("XAUUSD demo · Fresh evaluation started",
                     (f"Attempt: {number}", f"Virtual balance: ${balance}", "Target: $5,150.00",
                      "Account: Flat and verified", f"Started: {date}"), TRADE)
    if event in BREACHES:
        lines = [f"Rule breached: {BREACHES[event]}", f"Attempt: {number}", f"Time: {date}",
                 f"Balance: ${balance}", f"Equity: ${equity}", f"Open positions: {count}"]
        if float(floor) > 0:
            lines.append(f"Equity floor: ${floor}")
        lines.append("New entries stopped. A fresh attempt starts when the demo is flat and verified, within the test window.")
        return Alert("XAUUSD demo · Evaluation account breached", lines, CRITICAL)
    return None


def format_samples(now):
    stamp = trade_stamp(now)
    stats = ("5000.00", "5000.00", "5000.00", "0", "1")
    events = [
        (str(int(now.timestamp())), "1", "daily_loss_breach", "4780.00", "4740.00", "4750.00", "1", "0"),
        (str(int(now.timestamp())), "2", "retry_started", "5000.00", "5000.00", "0.00", "0", "0"),
    ]
    samples = [status_alert("awaiting_market", stats, now),
               fill_alert("Asian Range Filtered", "Buy", .02, 3540.250, stamp,
                          f"Floating P&L at {stamp}: $+3.25", "active"),
               fill_alert("Asian Range Filtered", "Buy", .02, 3552.250, stamp,
                          "Net booked trade P&L through this exit: $+23.80", "active", exit_time=stamp),
               *(attempt_alert(row) for row in events),
               status_alert("evaluation_passed", ("5150.00", "5150.00", "5000.00", "0", "2"), now),
               status_alert("trade_permission_disabled", None, now),
               status_alert("window_complete", stats, now)]
    lines = []
    for sample in samples:
        lines.extend((sample.headline, *sample.lines, ""))
    return Alert("TEST ONLY · XAUUSD demo message formats",
                 ("Sample values. No trade, breach or reset occurred.", "", *lines), TRADE)


def report(state, stats, deals, now, ledger, ledger_path, send=notify_telegram, events=(), *, positions=None):
    if now.timestamp() < START:
        return True
    logged = ledger.setdefault("attempt_events", [])
    observed_attempt = int(stats[4]) if stats and len(stats) == 5 else 0
    for row in events:
        if row[2] == "retry_started" and int(row[1]) > observed_attempt:
            continue
        key = ":".join(row[:3])
        message = attempt_alert(row)
        if message is None or key in logged:
            continue
        if not send(message):
            return False
        logged.append(key)
        write_json(ledger_path, ledger)
    for ticket, message in fill_messages(deals, state=state, positions=positions, checked_at=now):
        if ticket in ledger["fills"]:
            continue
        if not send(message):
            return False
        ledger["fills"].append(ticket)
        write_json(ledger_path, ledger)
    if state == ledger["state"]:
        return True
    journal_breach = state in BREACHES and stats and len(stats) == 5 and any(
        row[1] == stats[4] and row[2] == state for row in events
    )
    if not journal_breach and not send(status_alert(state, stats, now)):
        return False
    ledger["state"] = state
    write_json(ledger_path, ledger)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", type=Path, required=True)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--probe", action="store_true", help="Check Telegram access without sending")
    action.add_argument("--send-format-test", action="store_true", help="Post one clearly labeled format sample")
    parser.add_argument("--terminal", type=Path)
    parser.add_argument("--expected-login", type=int)
    parser.add_argument("--expected-server")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    load_dotenv(args.settings)
    if args.probe:
        accessible = telegram_chat_accessible()
        print("TELEGRAM_CHAT_ACCESSIBLE=" + str(accessible).lower())
        return 0 if accessible else 1
    if args.send_format_test:
        delivered = notify_telegram(format_samples(datetime.now(timezone.utc)))
        print("TELEGRAM_FORMAT_TEST_ACCEPTED=" + str(delivered).lower())
        return 0 if delivered else 1
    if not all((args.terminal, args.expected_login, args.expected_server, args.output)):
        parser.error("MT5 path, pinned demo identity and output are required")
    import MetaTrader5 as mt5

    app = args.terminal.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    ledger_path = args.output / "telegram-delivered.json"
    ledger = (json.loads(ledger_path.read_text(encoding="utf-8"))
              if ledger_path.exists() else {"state": None, "fills": []})
    status_path = args.output / "telegram-status.json"
    api = ReadOnlyTerminal(mt5)
    try:
        while True:
            now = datetime.now(timezone.utc)
            positions = None
            running = any(proc.info["exe"] and Path(proc.info["exe"]) == app
                          for proc in psutil.process_iter(["exe"], ad_value=""))
            if running and api.initialize(str(app), timeout=5000):
                try:
                    state, stats, deals, events = snapshot(api, now, args.expected_login, args.expected_server)
                    if deals:
                        positions = api.positions_get()
                finally:
                    api.shutdown()
            else:
                state, stats, deals, events = "terminal_unavailable", None, [], []
            healthy = report(state, stats, deals, now, ledger, ledger_path, events=events, positions=positions)
            write_json(status_path, {"timestamp": now.isoformat(), "ea_state": state,
                                    "last_alert": ledger["state"], "fills_reported": len(ledger["fills"]),
                                    "send_failed": not healthy})
            time.sleep(30)
    finally:
        api.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
