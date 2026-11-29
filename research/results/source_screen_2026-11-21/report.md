# XAUUSD source screen for weekly Atlas Access payouts

## What the sources offer

| Source | What is available | Local research decision |
| --- | --- | --- |
| [Gold Initial Balance Basic](https://ctrader.com/products/2160) | Free cTrader indicator for New York gold range levels. | Tested an independently defined, mechanical range-breakout hypothesis in MT5. The listing supplies levels, while the entry and risk rules below are ours. |
| [SmartTradeOnHoursBreak](https://ctrader.com/products/954) | Free cBot listing describes H1/H4 structure breaks, volume confirmation and volatility filters. | The compiled cTrader product has a different runtime and the listing leaves entry details unspecified. Its published multi-day signal cadence also limits its use as a weekly payout candidate. |
| [Volatility Sniper Breakout BETA](https://ctrader.com/products/1847) | Free cBot listing describes consolidation, OCO stops and ATR-based exits. | Documented as a compression-breakout idea. The listing does not specify the consolidation formula or defaults needed to reproduce trades in MT5. |
| [XAUBOT dashboard](https://dashboard.xaubot.com/login) | Sign-in is required. The [15-day trial](https://xaubot.com/pricing/) is tied to a demo account. | A fresh XAUBOT EA test needs an authorized MT5 export, settings and working demo license. The [Razor Gold guide](https://xaubot.com/xaubot-razor-guide/) documents a pending-order breakout mode, spread protection and cooldown, with the exact entry logic inside the bot. |

The project owner reports Luna, Velora and Aurion as part of the XAUBOT lineage. XAUBOT independently publishes [Velora](https://xaubot.com/xaubot-velora-guide/) and [Aurion](https://xaubot.com/xaubot-aurion-guide/) manuals. The latest failed local trial was [Aurion](../aurion_mt5_trial/report.md). The supplied Luna configuration failed the [earlier native MT5 screen](../guarded_retained_mt5/payout_decision.md). The source family is a single line of research when assessing diversification. No separate Julian or Orion file was identified in the supplied downloads.

## Native MT5 screening result

The test marks the 09:30–10:30 New York range on four M15 bars. Between 10:45 and 12:00 New York, the previous closed bar must clear the range by 0.10 ATR(14). The EA checks the first observed tick of each eligible M15 bar. If a history, quote, spread or other entry check fails, the bar is skipped. The EA attempts at most one entry per day. It uses 0.02 lots at 1:100 for evaluation, a one-ATR stop, a 1.5-ATR target, the existing $0.35 spread limit, and a $35 planned-risk ceiling including a $5 reserve. It attempts any remaining exit from 15:30 New York. Time conversion follows U.S. daylight saving. [Native tester source](../../mt5_retained/GoldNYInitialBalance.mq5)

| January–October 2026 | Result |
| --- | ---: |
| Real ticks | 80,478,503, with 100% history quality |
| Closed trades | 75 |
| Win rate | 29/75, or 38.7% |
| Native net P&L | +$53.56 |
| Profit factor | 1.06 |
| Maximum native equity drawdown | 3.71% |
| Net after another $1 per round trip | −$21.44 |
| Net after removing best 1 / best 3 trades | +$10.57 / −$74.34 |
| Atlas Access result | 30-day inactivity breach on March 11, 2026, at 17:00 UTC |
| Balance at breach | $4,888.16 |

The full-window trading P&L includes deals after the modeled breach. The attempt closed 12 trades before failing. It never reached funding or a payout. The candidate failed the 1.30 minimum PF and no-breach gates, so combination testing did not proceed. [MT5 HTML](2026_portfolio_mask5_NYIBscreen.htm) · [Native deal export](2026_portfolio_mask5_NYIBscreen_deals.csv) · [Metrics and ablation](metrics.json) · [Quote-level Atlas replay](ny_initial_balance_evaluation.json)

## Existing pair and weekly pace

Standard Access opens the first funded payout window after 28 days and the following windows every 14 days. Access with the Weekly Payout add-on opens after 14 days and then every seven days. Base eligibility still includes three days at or above 0.5% per cycle, the profit threshold, and a lifetime best day no greater than 20% of profit since the last payout. At a 90% split, receiving $100 requires about $111.11 in withdrawable profit. A $25 lifetime best day raises the consistency requirement to $125. [Atlas payout timing](https://help.atlasfunded.com/payouts) · [Weekly add-on](https://help.atlasfunded.com/add-ons) · [Consistency](https://help.atlasfunded.com/consistency)

The retained pair's native continuous funded path had **41 positive weeks out of 77 full UTC calendar weeks**, averaging **+$8.22** per week before modeled Atlas deductions. Its strongest week made **+$132.78**, with three $25 days. The lifetime best day at that point was $59.56, requiring **$297.80** in cycle profit. Zero full calendar weeks met all three standalone profit gates. This weekly tally is diagnostic because profits can carry across weeks until a payout.

The continuous tick replay with the Weekly add-on produced **two hypothetical $100 receipts, 356 days apart**, on the same October 28, 2025 and October 19, 2026 dates as standard Access. This matches fixed native orders to the archived bid/ask path using the project payout ledger, with first/subsequent waits changed to 14/7 days. It assumes approval, excludes the add-on fee, and has partial historical Atlas news coverage. [Weekly profit ledger](retained_baseline_weeks.csv) · [Weekly add-on replay](retained_baseline_weekly_replay.json)

The next candidate must fill an underserved part of the trading week and earn its place on a single shared native MT5 account. For qualifying standalone tests, compare against the frozen pair and record blocked simultaneous orders, peak aggregate risk, qualified payout weeks, time to cash, breaches, and cash after fees across matched starts. The VPS forward-test window stays separate from local candidate development.
