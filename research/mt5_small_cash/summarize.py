"""Verify and summarize only the final native small-account experiments."""
import json
from pathlib import Path

from scripts.research.luna_six_month_audit import read_report
from research.mt5_small_cash.run import BASE, RESULTS

NAMES = {"MixedBracket": "Portfolios 1 + 2", "P2Bracket": "Portfolio 2", "LunaTape": "Luna recorded basket starts"}
PARENT = RESULTS.parent


def row(path, label, year):
    m, fills = read_report(path)
    expected_end = "2026.11.01" if year == 2026 else "2026.01.01"
    assert f"{year}.01.01 - {expected_end}" in m["Period"]
    assert m["History Quality"] in ("100% real ticks", "99% real ticks")
    ticks = int(m["Ticks"].replace(" ", ""))
    assert ticks == (80478503 if year == 2026 else row.ticks_2025)
    opened = high = 0
    for fill in fills:
        assert abs(fill["volume"]-.01) < 1e-8
        opened += 1 if fill["action"]=="in" else -1
        high = max(high, opened)
        assert opened >= 0
    assert opened == 0 and high <= 1
    trades = int(m["Total Trades"].replace(" ",""))
    assert len(fills)==trades*2
    pnl = float(m["Total Net Profit"].replace(" ",""))
    assert abs(pnl-sum(d["profit"]+d["fee"]+d["swap"] for d in fills))<.015
    pf=m["Profit Factor"] if trades else "n/a"
    return f"| {year} | {label} | {trades} | {high} | {pnl:+.2f} | {pf} | {m['Equity Drawdown Relative']} | {pnl-.1*trades:+.2f} |"


def table():
    return ["| Year | Book and exit | Trades | Peak open | MT5 net USD | PF | Max relative equity DD (USD at that peak) | Net with extra $0.10/trade |",
            "|---|---|---:|---:|---:|---:|---:|---:|"]


def write():
    row.ticks_2025 = 76_283_540
    lines = ["# XAUUSD on $100 and the separate Atlas portfolio", "",
             "Native MT5, 0.01 lot, 1:100 leverage, archived Exness bid/ask ticks. The common window is January–December 2025 and January–October 2026. Each account starts fresh. The extra-cost column is a sensitivity calculation on the same fills.",
             "", "## $100 native results", "", *table()]
    for y in (2025,2026):
        path = RESULTS/"CashLuna2025Full.htm" if y==2025 else RESULTS/"CashLuna2026Full.htm"
        lines.append(row(path,"Luna EX5, research risk preset",y))
        for book,name in NAMES.items():
            if book!="LunaTape":
                old="Mixed" if book=="MixedBracket" else "P2"
                lines.append(row(RESULTS/f"CashTrain{y}_{old}_3_0.htm",name+", original stops",y))
            for trail in (0,1):
                label=name+(", trailing" if trail else ", fixed exits")
                lines.append(row(RESULTS/f"CashTickFloor{y}_{book}_3_{trail}.htm",label,y))
            lines.append(row(RESULTS/f"CashGuardFive{y}_{book}_1_1.htm",name+", trailing and $5 guard",y))
    lines += ["","Original portfolio stops trade only when the loss at the stop plus a $0.10 allowance fits 1% of equity, capped at $1. Tight stops round down to an executable tick. Portfolio tight-stop tests target twice the stop distance. Trailing activates after a $1 favorable gold move and trails by $0.50. The five-dollar guard checks remaining headroom before entry and closes open exposure if the equity drop from its peak reaches $5. It can leave the book idle. Guarded Portfolio 2 last traded on March 6 in 2025 and February 20 in 2026. Its 2026 gain of $0.82 on 18 trades becomes a $0.98 loss if each round trip costs an additional $0.10.",
              "", "The compiled Luna uses its own exits. Its separate trailing comparison replays only the first entry of original recorded baskets, skips grid additions, and closes on the basket-flat notification or the research stop. The binary and the basket replay are different experiments.",
              "", "Native Luna January cap probes used one, two and three permitted positions. All six probes reached a peak of one. The one-position full-year accounts also finished flat. The portfolio books with a three-position limit also peaked at one or zero.",
              "", "## $5,000 Atlas Access research", "",
              "| Year | Portfolio | Funded net after modeled trading costs | PF | Max equity DD | Longest entry gap | Withdrawal months / observed | Modeled cash before account fees |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    data=json.loads((PARENT/"path_hunt_100/small_cash_followup_standard_atlas.json").read_text())
    for key, rec in sorted(data.items()):
        year, book=key.split("_")
        label={"MixedAdaptive":"Combined baseline","AbsorptionIdle":"Baseline plus absorption","SpreadRecoveryIdle":"Baseline plus spread recovery"}[book]
        cash=sum(p["modeled_cash"] for p in rec["payouts"])
        lines.append(f"| {year} | {label} | {rec['net']:.2f} | {rec['pf']:.2f} | {rec['dd']:.2f}% | {rec['max_calendar_gap_days']} days | {', '.join(rec['payout_months'])} / {rec['months_observed']} months | ${cash:.2f} |")
    lines += ["", "The candidate looks for unusually high tick activity in a compressed 15-minute range, with a close toward the opposite end of the preceding hour’s move. It uses only completed bars and adds signals to empty baseline decision blocks. Both modeled funded accounts remained active. The addition moved the 2025 payout from October 6 to September 8. In 2026 the replacement trade lost $23.82 and displaced a $26.67 loss. Neither year had an extra withdrawal. The separate spread-recovery signal produced only two candidate blocks per year. Its funded P&L and withdrawals matched the baseline in both years.",
              "", "The standard Access schedule used here opens after 28 days and repeats every 14 days. The account simulator covers selected historical USD announcements. Complete historical news compliance and actual cash receipts remain unverified. [Atlas Access rules](https://help.atlasfunded.com/access)"]
    (RESULTS/"SUMMARY.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":
    write()




