from datetime import datetime, timezone
import json
from types import SimpleNamespace

from scripts.december_observer import START
from scripts.december_telegram import ATTEMPT_EVENTS, EA_STATUS, fill_messages, format_samples, read_attempt_events, report, snapshot


def deal(ticket, position, entry, magic, profit=0, symbol="XAUUSDm"):
    return SimpleNamespace(ticket=ticket, position_id=position, symbol=symbol, entry=entry,
                           magic=magic, time_msc=(START + ticket) * 1000, volume=.02,
                           price=2500., type=0 if entry == 0 else 1, profit=profit,
                           fee=-.05, commission=-.10, swap=0)


def test_only_december_fills_including_manual_close():
    opening, closing = deal(1, 100, 0, 7320), deal(3, 100, 1, 0, profit=10)
    foreign = deal(2, 200, 0, 7311)
    messages = list(fill_messages([closing, foreign, opening]))
    assert [key for key, _ in messages] == ["1", "3"]
    assert "Entry filled" in messages[0][1].headline
    assert "Exit filled" in messages[1][1].headline
    assert "Net booked trade P&L through this exit: $+9.70" in messages[1][1].lines
    assert any(line.startswith("Entry time: ") for line in messages[1][1].lines)
    assert any(line.startswith("Exit time: ") for line in messages[1][1].lines)


def test_entry_reports_current_position_pl_and_latest_atlas_status():
    opening = deal(1, 100, 0, 7324)
    position = SimpleNamespace(identifier=100, profit=-2.5, swap=-.1)
    now = datetime.fromtimestamp(START + 120, timezone.utc)
    [(_, alert)] = list(fill_messages([opening], state="active", positions=[position], checked_at=now))
    assert "Strategy: London Momentum Tight" in alert.lines
    assert "Entry time: 21 Nov 2026 00:00:01 IST" in alert.lines
    assert "Floating P&L at 21 Nov 2026 00:02:00 IST: $-2.60" in alert.lines
    assert "Atlas demo check at poll: Active, no monitored breach reported" in alert.lines


def test_close_before_poll_and_stale_atlas_check_remain_distinct():
    opening = deal(1, 100, 0, 7324)
    [(_, alert)] = list(fill_messages([opening], state="ea_status_unavailable", positions=()))
    assert "Floating P&L: Position was already closed when checked" in alert.lines
    assert "Atlas demo check at poll: EA status missing or stale" in alert.lines


def test_reports_only_confirmed_sends_and_does_not_repost(tmp_path):
    path = tmp_path / "ledger.json"
    now = datetime.fromtimestamp(START + 10, tz=timezone.utc)
    fills = [deal(1, 100, 0, 7324)]
    ledger = {"state": None, "fills": []}
    assert not report("active", None, fills, now, ledger, path, send=lambda _: False)
    assert not path.exists()
    sent = []

    def send(message):
        sent.append(message)
        return True

    assert report("active", None, fills, now, ledger, path, send)
    assert report("active", None, fills, now, json.loads(path.read_text()), path, send)
    assert len(sent) == 2


def test_pass_remains_visible_when_order_permission_is_off(tmp_path):
    files = tmp_path / "Files"
    files.mkdir()
    now = datetime.fromtimestamp(START + 10, tz=timezone.utc)
    (files / EA_STATUS).write_text(f"{now:%Y.%m.%d %H:%M:%S},evaluation_passed,5150.00,5150.00,5000.00,0")
    terminal = SimpleNamespace(connected=True, commondata_path=tmp_path, trade_allowed=False)
    account = SimpleNamespace(trade_mode=0, login=123, server="Demo")
    api = SimpleNamespace(terminal_info=lambda: terminal, account_info=lambda: account,
                          history_deals_get=lambda *args: [])
    assert snapshot(api, now, 123, "Demo")[0] == "evaluation_passed"
    assert snapshot(api, now, 124, "Demo") == ("account_identity_refused", None, [], [])


def test_eval_launch_alert_is_sent_while_market_is_closed(tmp_path):
    path = tmp_path / "ledger.json"
    now = datetime.fromtimestamp(START + 10, tz=timezone.utc)
    ledger = {"state": None, "fills": []}
    sent = []
    assert report("awaiting_market", None, [], now, ledger, path, lambda alert: sent.append(alert) or True)
    assert sent[0].lines[0] == "Evaluation started. Waiting for the XAUUSD market to open."
    assert json.loads(path.read_text())["state"] == "awaiting_market"


def test_reports_breach_and_real_retry_even_between_polls(tmp_path):
    path = tmp_path / "ledger.json"
    now = datetime.fromtimestamp(START + 100, tz=timezone.utc)
    breach = (str(START + 11), "1", "daily_loss_breach", "4970.00", "4720.00", "4750.00", "1", str(START))
    restart = (str(START + 50), "2", "retry_started", "5000.00", "5000.00", "0.00", "0", str(START + 50))
    sent = []
    ledger = {"state": "active", "fills": []}
    send = lambda alert: sent.append(alert) or True
    assert report("active", ("4850", "5000", "5000", "0", "1"), [], now, ledger, path, send, [breach, restart])
    assert len(sent) == 1
    active_retry = ("5000.00", "5000.00", "5000.00", "0", "2")
    assert report("active", active_retry, [], now, ledger, path, send, [breach, restart])
    assert [a.headline for a in sent] == [
        "XAUUSD demo · Evaluation account breached", "XAUUSD demo · Fresh evaluation started",
    ]
    assert report("active", active_retry, [], now, json.loads(path.read_text()), path, send, [breach, restart])
    assert len(sent) == 2


def test_format_test_is_labeled_and_fits_in_one_message():
    alert = format_samples(datetime.fromtimestamp(START, tz=timezone.utc))
    assert "TEST ONLY" in alert.headline
    assert "No trade, breach or reset occurred." in alert.lines[0]
    assert len(alert.html()) < 4096


def test_partial_or_invalid_attempt_rows_do_not_interrupt_reporting(tmp_path):
    files = tmp_path / "Files"
    files.mkdir()
    paths = files / ATTEMPT_EVENTS
    paths.write_text(f"{START},1,started,5000,5000,0,0,{START}\n"
                     f"{START + 1},1,daily_loss_breach,4900,NaN,4750,0,{START}\n"
                     f"{START + 2},1,daily_loss_breach,4900,4740,4750,\n")
    terminal = SimpleNamespace(commondata_path=tmp_path)
    assert [row[2] for row in read_attempt_events(terminal)] == ["started"]
