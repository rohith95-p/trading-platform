# XAUUSD strategy search, December 3, 2026

## Requirements

1. Trade XAUUSD only in research. Use the verified Exness XAUUSDm bid/ask archive for execution. Other instruments may supply features from completed bars. Keep the VPS roster and December forward sample separate from candidate selection.
2. Deduplicate by the entry mechanism and information used. A new indicator, time window, position size or stop on a rejected setup does not make it a new strategy. Document prior tests and unavailable inputs. Use 2024 for diagnostic context, 2025 and January–October 2026 for the fixed comparison. All three periods have informed earlier project research. A future shadow period is required for independent evidence.
3. Freeze one specification per surviving idea before the screen. Time-align features causally. Reject stale or incomplete feature windows and compare filled timestamps and directions. Cap each candidate at one entry per UTC day, enter on the first quote within a minute of the next M15 open, and close by eight hours or 20:00 UTC. Hold no overnight positions in the screen. Use a 2 ATR stop and 3 ATR target with the existing $35 risk budget including $5 reserve. Try 0.02 lots, then 0.01 when needed, with 0.01 lots funded. Do not change exits or lots to rescue a failed run.
4. Use the existing real-quote cost model with spread, commission and slippage. Require same-quote replay for intratrade equity. Test each candidate separately and measure net P&L, PF, expectancy, wins, after-cost P&L with the best trade removed, and equity drawdown. Record calendar-month uncertainty and multiple-testing correction. Run a $1 per round-trip cost sensitivity. Do not infer confidence from a positive sample with few trades.
5. Atlas Access evaluation uses a $5,000 start, $150 closed-profit target, 5% daily loss, 10% trailing equity loss, 1:100 margin and 30-day inactivity. A pass activates a fresh modeled funded attempt on the next business day. Funded uses 3% daily loss, 6% trailing equity loss, 30-day inactivity, MT5 1:50, attached stops, Protector at $100 floating loss, and the published margin rule. Account-wide exposure, including other legs, counts. Veto known news at entry, apply eligible profit deductions for news and sub-three-minute exits, and preserve any resulting halt. Historical all-currency event coverage is incomplete. [Atlas Access](https://help.atlasfunded.com/access) · [News](https://help.atlasfunded.com/news-trading) · [Short trades](https://help.atlasfunded.com/short-trades) · [Permitted practices](https://help.atlasfunded.com/prohibited-practices)
6. Model standard 28/14-day payout timing and the optional 14/7-day scenario. Apply the 90% split, three qualifying 0.5% days and 20% best-day consistency. Report payout count, cash and dates before fees and the incremental cash after equal account fees. Checkout activation and add-on fees are unverified. [Atlas payouts](https://help.atlasfunded.com/payouts) · [Consistency](https://help.atlasfunded.com/consistency)
7. Advance a direction candidate to native MT5 when its 2025 and 2026 standalone screen shows at least 20 trades per period, PF at least 1.30, positive net expectancy after removing its best trade, and positive net under the $1 stress. Standalone inactivity is diagnostic for an add-on. In the combined test require both evaluation passes, no observed portfolio breach, and more payout cash than the original and AI-only benchmarks under the same schedule and fee scenario. A faster first payout is secondary. If no idea clears the economic screen, run at most one native diagnostic on the highest minimum two-period PF among ideas with 20 trades per period, if reproducible, without changing the admission decision.

## Candidate inventory and deduplication

Setup names label experimental rules. Published work motivates mechanisms and does not establish XAUUSD profitability.

| # | Idea | Eligibility and frozen trigger or reason |
|---:|---|---|
| 1 | Spread recovery | Screen. Fade a prior M15 body of at least 0.8 prior ATR after its opening spread exceeds 1.35 times the previous 32-bar median and falls back to at most 1.10 times it. Require recovery of at least 15% of the shock on the confirmation candle. |
| 2 | Semivariance rotation | Screen. Across four closed M15 returns, follow the dominant sign when it accounts for at least 80% of squared changes, total energy exceeds 1.5 times the prior disjoint hour, and dominance has just flipped. |
| 3 | Minute breadth divergence | Screen. In a complete 15-minute block, a close-to-close move of at least 0.5 prior M15 ATR conflicts with at least 9 of 14 within-block M1 close changes of at least $0.05 in the other direction. Trade with breadth. |
| 4 | Friday inventory unwind | Screen. At 15:00 UTC Friday, fade the preceding four completed weekday sessions' move when it exceeds 1.25 daily ATR. |
| 5 | Month-end inventory unwind | Screen. At 15:00 UTC on the final calendar weekday before the month changes, fade the month-to-date move from the prior month-end if its magnitude is at least 2%. The current day's close is excluded. |
| 6 | Monday gap acceptance | Screen. At 08:00 UTC on Monday, require the first observed Monday open to gap at least 0.15 prior daily ATR from Friday's final close. Both preceding contiguous M15 closes must retain at least half that gap. Enter in the gap direction. |
| 7 | Platinum residual convergence | Screen if feed is complete. On aligned hourly-clock changes calculated from closed M15 bars, remove gold's trailing 480-observation beta to platinum. Fade a residual that crosses 2 prior residual standard deviations. |
| 8 | Platinum/palladium disagreement | Screen if feeds are complete. Over two hours, platinum and palladium each exceed 1.25 of their own prior 480-observation return standard deviations in opposite directions. Follow platinum only while gold's own absolute move is below 0.5 of its normal scale. Trigger on the new disagreement. |
| 9 | Oil and equity risk shock | Screen if feeds are complete. Follow a safe-haven hypothesis when hour-on-hour WTI rises at least 2 of its prior 480-observation standard deviations and US500 falls by at least 1.5. Require gold to have moved less than 0.5 of its own normal scale. |
| 10 | Brent–WTI shock | Screen if feeds are complete. For two-hour returns, buy gold when Brent outperforms WTI by 2 trailing standard deviations and Brent rises. Require gold's prior move below 0.75 of its own standard deviation. Trigger on threshold crossing. |
| 11 | Joint crypto liquidation | Screen if feeds are complete. Buy gold when one-hour BTC and ETH returns each cross below −2.0 of their respective trailing standard deviations on the same closed block and gold has not risen above 0.5 standard deviations. |
| 12 | Equity sector divergence | Screen if feeds are complete. Buy gold when Nasdaq underperforms US500 by 2 standard deviations on a two-hour change, the broad index is within one standard deviation, and gold's own move remains below half its usual scale in absolute value. |
| 13 | Asian range breakout at a changed hour | Remove. Same mechanism as Asian Range Filtered and Asian Breakout. |
| 14 | London EMA and same-direction candle continuation | Remove. Retained London Momentum Tight. |
| 15 | London open range retest | Remove. Prior public ORB and break/retest studies. |
| 16 | New York sweep and reclaim | Remove. Prior NY reversal and failed range break candidates. |
| 17 | Previous-day high/low breakout | Remove. Prior-day breakout and Turtle studies. |
| 18 | Donchian expansion | Remove. Frozen 21-setup search. |
| 19 | EMA ribbon with directional filters | Remove. EMA Stack is retired. |
| 20 | Parabolic SAR filtered by a long EMA | Remove. SAR and BigBeluga comparison. |
| 21 | Daily RSI(2) trend pullback | Remove. Prior public pullbacks and ten-setup batch. |
| 22 | Kaufman adaptive cross or delayed entry | Remove. Original and follow-through variants. |
| 23 | MACD zero crossing with an ATR band | Remove. Native MACD variants. |
| 24 | Silver-led gold catch-up | Remove from new search. Existing research candidate with a funded comparison. |
| 25 | DXY and yields agreement | Remove. Prior DXY/yield and delayed macro studies. |
| 26 | CPI/FOMC post-release continuation | Remove. Prior post-release drift and macro studies. |
| 27 | Squeeze then VWAP break | Remove. Compression/VWAP Atlas tests. |
| 28 | Quote-volume spike continuation | Remove. Prior tick-activity impulse and volume search. |
| 29 | COMEX aggressor imbalance persistence | Data gate. Requires historical GC trades with execution side and size. Already registered as a research lead. |
| 30 | Shanghai–London premium convergence | Data gate. Requires timestamped local and international benchmarks and FX. |
| 31 | COMEX forward-curve inventory shock | Data gate. Requires synchronized front and deferred executable quotes with roll provenance. |
| 32 | Gold options skew repricing | Data gate. Requires timestamped options chains and stable delta interpolation. Existing GVZ series measures volatility level. |
| 33 | LBMA auction residual | Data gate. Requires timestamped auction results and executable spread data. |

## Additional hypotheses frozen before their own screen

The first twelve outcomes were already known. The following hypotheses retain the same cost, risk, time and admissibility rules. Their results remain exploratory on the same dates.

| # | Idea | Eligibility and frozen trigger or reason |
|---:|---|---|
| 34 | Lag-one reversal regime | Screen. Over 64 contiguous M15 log returns ending before the latest two bars, require lag-one autocorrelation at or below −0.35. Fade two consecutive same-sign bar moves each at least 0.2 entry ATR in magnitude on the first such signal in the state. |
| 35 | Prior-day excursion imbalance | Screen. At 08:30 UTC, if the last complete weekday's high-to-open excursion is at least three times its open-to-low excursion, and total range is at least the prior 14-day ATR, sell if its close gave back at least 70% of its upward excursion. Reverse for the downside case. Only yesterday's geometry determines direction. |
| 36 | Gold–equity correlation flip | Screen. Use non-overlapping closed hourly samples. Require the preceding 96 gold–US500 returns to have correlation no higher than −0.25 and the latest 24 before the current return to have correlation at least +0.40. Follow a current US500 move of at least 1.5 of its normal standard deviation while the gold move is no more than 0.35 of its own. Trigger on the first eligible shock. |
| 37 | Curved intraday retracement | Screen. Using eight contiguous M15 closes, compare the two middle closes with a straight line interpolated between the first and final closes. Both middle deviations must be at least 0.65 ATR in the same direction, the endpoints must differ by less than 0.25 ATR, and the last close must continue moving away from the middle. Follow that recovered direction when this state begins. |
| 38 | GLD secondary-market premium displacement | Data gate. Requires contemporaneous indicative NAV and executable GLD quotes. The archive's GLD share creations measure a different event. |
| 39 | Gold option dealer gamma flip | Data gate. Needs dated, strike-level option positions or a defensible dealer position estimate plus executable underlying data. Published implied volatility alone is insufficient. |
| 40 | Central-bank gold purchase surprise | Data gate. Needs point-in-time release timestamps and market expectations for changes in central-bank gold holdings. Revised reserve snapshots do not reconstruct the decision feed. |

The correlation feature uses aligned hourly observations within original joint-session timestamps and samples completed bars only. The lag-one window crosses neither a maintenance gap nor a weekend. The spread and profitability assumptions are unchanged.

For outside markets, require at least 90% contemporaneous coverage at 15-minute signal decisions in their shared 07:15–16:30 UTC weekday window. Missing bars remain missing. Normalize returns with the prior 480 observations only and use a minimum 300 valid observations for those rolling statistics. For all signals skip a decision when the last bar is incomplete or the next entry bar is discontinuous. [Intraday precious-metals evidence](https://pmc.ncbi.nlm.nih.gov/articles/PMC5407636/) · [Gold and other asset spillovers](https://www.sciencedirect.com/science/article/pii/S1059056022002143) · [Gold price jumps and order flow](https://www.sciencedirect.com/science/article/pii/S1057521925004673) · [Liquidity and price impact](https://arxiv.org/abs/1009.2928)
