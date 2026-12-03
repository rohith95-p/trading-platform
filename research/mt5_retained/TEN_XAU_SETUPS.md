# Ten independent XAUUSD setup tests

This batch tests established signal families with fixed formulas adapted to the local XAUUSD archive. The individual tests use an empty account and never import the retained portfolio's entries. The existing portfolio remains the payout benchmark. The indicator definitions and academic findings motivate the hypotheses. Their published results come from other markets or periods and do not establish an XAUUSD edge.

| Setup | Fixed trigger |
|---|---|
| Daily momentum | Use the prior day's confirmed 20-day return. At 08:00 UTC, follow a move beyond ±0.8%. [Time-series momentum research](https://www.aqr.com/Insights/Datasets/Time-Series-Momentum-Original-Paper-Data) |
| U.S. session drift | At 15:30 UTC, follow the 08:30–09:00 New York move if it exceeds 0.6 ATR. [Intraday momentum research](https://doi.org/10.1016/j.jfineco.2018.05.009) |
| Daily RSI(2) pullback | At 08:30 UTC, buy a daily RSI below 15 when the prior daily close is above its EMA100, or sell above 85 when the close is below the EMA100. Use only completed daily bars. [RSI definition](https://www.metatrader5.com/en/terminal/help/indicators/oscillators/rsi) |
| Bollinger re-entry | On M15, wait for a close back through the two-standard-deviation band with ADX below 22. [Bollinger's indicator rules](https://www.bollingerbands.com/bollinger-band-rules) |
| MACD zero cross | Follow the M15 crossing of the 12/26 EMA difference through zero. [MT5 MACD definition](https://www.metatrader5.com/en/terminal/help/indicators/oscillators/macd) |
| Heikin-Ashi flip | After two opposite transformed candles, follow a confirmed flip with a body larger than 0.25 ATR. [Technique background](https://cmtassociation.org/presenter/dan-valcu/) |
| Tick-activity impulse | Follow an M15 body exceeding 1.1 prior ATR with more than 1.8 times the median quote activity at that time of day. [Broker tick-volume definition](https://www.mql5.com/en/docs/constants/structures/mqlrates) |
| New York gap fade | Compare the 09:30 New York open with the last confirmed 16:00 New York close. Fade a gap beyond 1.5 prior ATR only after the first M15 candle starts reversing. |
| Post-release drift | Follow a move larger than 0.65 prior ATR measured 30 minutes after a verified U.S. release in the selected archive categories. [Research on gold and U.S. announcements](https://scholars.hkbu.edu.hk/en/publications/what-moves-the-gold-market/) |
| Kaufman adaptive crossing | Require price to cross its adaptive average by 0.35 ATR with efficiency ratio at least 0.55. [Adaptive average definition](https://www.tradingview.com/support/solutions/43000773012-kaufman-s-adaptive-moving-average-kama/) |

## Risk and comparison

Screen on the original broker bid/ask ticks in 2024, 2025, and January–October 2026. Open at the first eligible quote after the signal is known, with up to one trade per UTC day. Use a two-ATR stop, three-ATR target, and an eight-hour or 20:00 UTC maximum hold. Apply modeled spread, commission, slippage, and the known-calendar entry veto. The screen settles a late gap at the last same-day quote when necessary, and the native tester also applies position management and consolidation exits from the research EA. That makes native results the execution check.

The initial screen used 0.02 lots and rejected orders beyond $35 planned loss including the $5 cost reserve. Many 2026 signals became ineligible. A second screen used the existing risk-ladder policy: use 0.01 lots when 0.02 exceeds that same budget, and reject an order if the minimum lot also exceeds it. Run the funded stage with a fresh $5,000 balance and 0.01 lots. Apply the same Atlas account audit and weekly-window assumptions as the prior portfolio comparison. The phases and P&L are simulations using the modeled calendar and rules.

In 2025 and 2026, no candidate shared more than 1.7% of its raw signal timestamps **and direction** with the retained portfolio. The most similar pair within the ten was Heikin-Ashi and the tick-activity impulse. They shared at most 4.7% of the union of their exact timestamp/direction pairs. These counts show signal diversity. They do not measure return correlation or prove portfolio benefit.

## Adaptive risk screen

| Setup | 2024 net / PF | 2025 net / PF | Jan–Oct 2026 net / PF | Reason to hold |
|---|---:|---:|---:|---|
| Daily momentum | −$345.01 / 0.78 | +$6.29 / 1.00 | −$204.17 / 0.91 | Years disagree, and 2025 was flat after costs. |
| U.S. session drift | +$95.08 / 1.12 | +$55.97 / 1.06 | −$114.14 / 0.87 | Gains in older years failed the PF threshold and reversed in 2026. |
| Daily RSI pullback | +$89.00 / 1.52 | −$6.66 / 0.98 | +$5.58 / 1.04 | Sparse signals and inactivity. |
| Bollinger re-entry | −$210.78 / 0.79 | −$186.84 / 0.87 | −$84.18 / 0.93 | Losses in all three full windows. |
| MACD zero cross | −$190.75 / 0.86 | +$5.10 / 1.00 | +$249.27 / 1.18 | A better 2026 with weak earlier results. |
| Heikin-Ashi flip | −$157.27 / 0.91 | +$105.94 / 1.04 | −$152.18 / 0.94 | Alternating results and low PF. |
| Tick-activity impulse | −$310.49 / 0.69 | −$495.81 / 0.70 | +$136.95 / 1.13 | 2025 trailing-drawdown stop and 2026 inactivity stop. |
| New York gap fade | −$2.34 / 1.00 | −$358.34 / 0.69 | −$102.42 / 0.82 | The reversal did not survive costs. |
| Post-release drift | +$8.07 / 1.03 | +$153.08 / 1.71 | −$138.77 / 0.56 | Sparse signals, inactivity and sign reversal. |
| Kaufman adaptive crossing | −$65.04 / 0.46 | +$32.68 / 1.34 | +$8.49 / 1.08 | Nine 2026 trades and repeated inactivity. |

No candidate met the after-cost, frequency and payout requirements in both comparison years. There were zero eligible modeled payouts across the adaptive-size screen. The unadjusted fixed-size screen returned one 2025 modeled receipt for Heikin-Ashi, but the complete 2025 evaluation had a loss and the 2026 evaluation was stopped for inactivity. Treat that early evaluation pass as a path-dependent outcome rather than repeatable edge.

## Native MT5 checks

MACD had the strongest 2026 screening P&L, session drift finished positive in two earlier years, and post-release drift had a stronger 2025 PF with a frequency problem. These were diagnostic priorities. Each was rerun as a separate native MT5 account in both comparison periods. Both passes were carried into fresh funded runs with the same weekly payout scenario.

| Standalone setup | 2025 evaluation P&L / PF and Atlas result | 2026 evaluation P&L / PF and Atlas result | Funded result |
|---|---|---|---|
| MACD zero cross | −$83.44 / 0.95, active at cutoff | +$209.81 / 1.14, passed | 2026, +$14.01 across 45 trades, PF 1.04, $0 payouts |
| U.S. session drift | +$8.02 / 1.01, passed earlier in the window | −$46.63 / 0.94, active at cutoff | 2025, −$129.51 across 33 trades, PF 0.61, $0 payouts |
| Post-release drift | +$126.26 / 1.65, inactivity stop | −$68.38 / 0.76, inactivity stop | No evaluation pass in either period |

The reported trading P&L covers the full corresponding MT5 window. The Atlas outcome is the first modeled account event. The older fixed-lot result and the adaptive recheck show why selection on a single reported PF can be misleading. None of the three native checks earned a funded receipt under the adaptive policy. Leave all ten as research candidates. The existing funded portfolio remains the benchmark for any future comparison.

Run with `python -m scripts.research.ten_xau_setups --output <isolated-results>` and repeat with `--adaptive`. For native checks, use `RetainedStructureResearch` with `-StructureStandalone -IncludeNewSetups -Roster portfolio -Mask 5`. Supply a single candidate's vector. That mode excludes the retained strategies and has no effect on the VPS EA.

## Entry refinements under Atlas constraints

The first batch changed lot sizing. This follow-up changes what qualifies as a trade. Freeze one entry variant per setup. Choose between 1.5 ATR and 2.0 ATR stops on 2024 results only, with a target equal to 1.5 times the stop. The 2024 rule favors an evaluation pass, then better after-cost expectancy, with at least 20 trades for MACD and session drift or 10 for the sparse news setup. Retain the $35 planned-loss cap and the modeled account and payout requirements.

| Setup | Change | Selected stop | 2024 development result at selected stop |
|---|---|---:|---|
| MACD | Require the EMA gap to cross a band of 0.18 ATR away from zero and agree with the prior daily 20-day trend. | 1.5 ATR | −$107.37 across 151 trades, active at cutoff. Both geometries lost. |
| U.S. session drift | Require both 15-minute candles in the opening impulse to agree. Keep the same later entry time. | 2.0 ATR | +$118.95 across 103 trades, passed. |
| Post-release drift | Require both post-release candles to travel in the same direction. Retain the 30-minute wait. | 2.0 ATR | +$55.31 across 20 trades, inactivity stop. |

| Tuned tick screen | 2025 P&L / PF and Atlas outcome | January–October 2026 P&L / PF and Atlas outcome |
|---|---|---|
| MACD | +$137.37 / 1.10, passed | −$481.02 / 0.68, trailing-drawdown stop |
| U.S. session drift | −$46.12 / 0.94, active at cutoff | +$35.75 / 1.06, active at cutoff |
| Post-release drift | +$62.75 / 1.49, inactivity stop | −$35.97 / 0.80, inactivity stop |

The post-release setup cannot support a standalone account with this sample. Test it as an add-on while retaining the original Asian and London entries at their original priority. A post-release entry is considered only when the account is flat, and the funded entry vector shares the audit's historical news calendar. The historical calendar is incomplete for all-currency Atlas coverage. A profitable window after 2024 does not constitute fresh deployment evidence because 2025 and 2026 were reviewed in prior research.

Use `python -m scripts.research.ten_xau_refinements --output <isolated-results> --baseline-vectors <market-structure-results>` to reproduce the frozen rules, stop choices and standalone or portfolio vectors. Use `-StandaloneStopATR` with the selected standalone stop. The satellite uses the existing two-ATR portfolio policy.

| Tuned native MT5 standalone | 2025 evaluation P&L / PF and Atlas outcome | January–October 2026 evaluation P&L / PF and Atlas outcome | Funded outcome |
|---|---|---|---|
| MACD | +$162.93 / 1.13, passed | −$342.70 / 0.76, still in evaluation | 2025, −$8.01 across three trades, no payout by cutoff. Funded phase began December 19. |
| U.S. session drift | −$97.39 / 0.88, still in evaluation | +$73.49 / 1.13, passed earlier in the window | 2026, −$73.88 across 28 trades, no payout by cutoff. Funded phase began July 30. |

The independent tick screen stopped tuned MACD for trailing drawdown in 2026. The native replay's different execution and consolidation exits left the Atlas model active with a loss. Both checks failed the qualification gate. The first and modified entry rules gained and lost in different years. This does not support either change as a standalone replacement.

### Post-release add-on beside the original portfolio

| Funded window | Original after-cost P&L | With post-release add-on | Original first modeled receipt | With post-release add-on |
|---|---:|---:|---|---|
| 2025 | +$345.46 | +$328.51 | $100 on Oct 28 | $100 on Nov 7 |
| Jan–Oct 2026 | +$313.22 | +$341.50 | $100 on Oct 19 | $100 on Sep 28 |

All four funded replays remained active through cutoff. The add-on delayed the 2025 receipt by ten calendar days and advanced the 2026 receipt by 21 days. Both portfolios produced $200 across both starts before identical account fees. In 2025 the seven news trades earned $12.36, while the positions they displaced in the original portfolio would have earned $29.31. In 2026 the ten news trades lost $6.82, while the displaced original trades lost $35.10. The improved 2026 portfolio P&L came from the changed exposure of the combined book. This is insufficient evidence for an independent edge or more payout cash.

Discarded a funded MT5 launch that reported zero ticks and reran the case in the isolated tester with other testing stopped. Only the verified real-tick replay is included above. The non-live regression suite passed 871 tests.

## Sparse strategies and the Kaufman follow-up

Apply the 30-day check to the entire account. Any opened trade resets the Atlas inactivity clock. A sparse leg can still contribute at portfolio level. In the 2026 replay, 11 trades from the original portfolio fell inside silver's 56-day standalone gap from June 8 to August 3. Three came from Asian Range Filtered and eight from London Momentum Tight. The original account's longest gap in that stretch was approximately 12 days. [Atlas inactivity rule](https://help.atlasfunded.com/inactivity) · [Original funded trade ledger](../results/guarded_retained_mt5/2026_portfolio_funded_mask5_phase_split_m01d01x5_trades.csv)

Both Asian setups met the 1.30 PF bar on their own in the 2026 phase-split funded replay but were stopped for inactivity. Filtered Asian plus London and the three-leg book both remained active and paid. The impulse retest and post-release drift also hit inactivity, but both lost in 2026 after costs. Native MACD lost $83.44 in the 2025 evaluation. It gained $209.81 in the 2026 evaluation and $14.01 once funded, with zero payouts. Those cases have separate profitability or payout limitations. [Guarded portfolio records](../results/guarded_retained_mt5/report.md)

The original Kaufman cross earned $32.68 at PF 1.34 in the 2025 adaptive-size screen and $8.49 at PF 1.08 in 2026. It lost money in 2024. The original 2026 result came from nine trades. Test two new variants: allow a cross up to four bars to meet the trend, efficiency and distance conditions, or wait for a pullback near the adaptive average to close back with the direction of its slope. Select a variant and a 1.5 or 2.0 ATR stop using 2024 only, with at least 25 trades, an evaluation pass preferred, then profitability without the best trade and expectancy. Keep the 1.5-to-1 reward-to-risk multiple. The selected variant was delayed follow-through with a two-ATR stop.

| Frozen Kaufman follow-through screen | Max evaluation lot | 2025 full window | 2026 through Oct |
|---|---:|---:|---:|
| Risk-capped sizing | 0.02 | −$301.59 / PF 0.77, trailing breach | −$131.42 / PF 0.87, active at cutoff |
| Larger-lot sensitivity | 0.03 | −$394.90 / PF 0.76, trailing breach | −$131.42 / PF 0.87, active at cutoff |

Both size profiles require planned stop loss plus reserve to fit $35, with fallback to smaller lots. Funded size remains 0.01. Larger evaluation sizing magnified losses in 2025. Replay both the original sparse Kaufman rule and the tuned follow-through as separate add-ons to the same original portfolio. Keep original entries at priority and apply the same payout model. For reproduction, run `python -m scripts.research.kaufman_portfolio_study --output <isolated-results> --baseline-vectors <market-structure-results>`.

The original cross was also checked at the higher lot ceiling. In 2025, six of its 13 fills fit 0.03 lots, increasing after-cost P&L from $32.68 to $50.02. In 2026, eight of nine trades needed 0.01 lots, one fit 0.02 and none fit 0.03. The higher ceiling therefore left 2026 unchanged. In the tuned follow-through, 59 of 119 trades used 0.03 lots in 2025 and the resulting loss grew. None of the 79 fills fit 0.03 lots in 2026.

| Native MT5 funded book | 2025 net / payouts | Jan–Oct 2026 net / payouts |
|---|---:|---:|
| Original portfolio | +$345.46 / $100 | +$313.22 / $100 |
| Original portfolio plus original Kaufman cross | +$292.27 / $100 | +$277.98 / $0 |
| Original portfolio plus tuned Kaufman follow-through | +$207.77 / $0 | −$31.87 / $0 |

Both Kaufman books passed their evaluations and all funded runs remained active through cutoff. The extra leg lowered eligible payout cash versus the baseline. In 2026, the original Kaufman cross contributed −$70.34 across five filled trades, while the tuned version contributed −$328.29 across 50. The 2025 original-Kaufman portfolio received its one payout on November 10, thirteen calendar days after the baseline. The funded runs apply the same weekly payout schedule and equal fee assumptions. No mismatched retained signals were detected. The native expert compiled with zero warnings or errors, and 872 non-live tests passed.
