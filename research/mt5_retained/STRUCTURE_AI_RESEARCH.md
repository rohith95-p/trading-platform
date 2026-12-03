# XAUUSD market-structure comparison

## Frozen design

Compare the existing Asian Range Filtered and London Momentum Tight book with a market-structure-aware selector, then add two independent setups to the enhanced book. Review the three books side by side in native MT5. Train the selector on 2024 closed outcomes. Use the original 2025 and January–October 2026 windows for comparison with the same quote archive and native order path. These later periods were already reviewed in earlier experiments. A separate forward sample is required before any deployment decision.

The AI uses pivots confirmed by five candles on either side to add trend alignment, the price's position between the prior confirmed extremes, and the range width relative to ATR to the first model's entry features. Freeze regularized logistic coefficients and the 20th percentile of training scores. Keep a retained signal when its score meets that threshold. A missing feature or a disagreement between the original native candidate and the scheduled candidate blocks that entry. The threshold is based on training data and never raised or lowered to force an entry near an inactivity deadline.

| New setup | Causal entry and exit |
|---|---|
| **Break and retest** | A candle closes 0.10 prior ATR through a confirmed swing. During the next eight candles, wait for a retest within 0.25 ATR, then a directional close at least 0.10 ATR back beyond the broken level. Cancel the pending entry if the close falls 0.20 ATR through the level against the move. Enter at the next M15 bar with a two-ATR stop and a three-ATR target. |
| **Failed range break** | In a two-to-six ATR range, require quiet recent movement and a one-sided wick beyond the confirmed boundary by at least 0.12 ATR. The directional candle must close back inside the range. Enter at the next M15 bar with a two-ATR stop and a two-ATR target. |

New candidates are admitted from 07:15 through 16:30 UTC, subject to the existing broker, news, spread, time and account gates. Prefer a retained signal that the AI approves. If both new patterns are present, prefer the retest. Enter a new setup only if flat, with at most one successful new setup entry per UTC day. While a new position is open, the retained legs cannot add exposure. Each new entry must fit the existing $35 stop-loss budget including the $5 reserve. New entries have the native consolidation and weekend exits, and also close after eight hours or by 20:00 UTC. This keeps position conflicts observable and prevents a scheduled candidate from becoming a filler trade.

## Account and payout tests

1. Reconcile HTML fills with native deal exports and match new entries to their original closed-bar signals. Report any disagreement with the retained candidate capture.
2. Reconcile both evaluation years, using after-cost P&L, PF, expectancy, equity drawdown, individual strategy contribution, and Atlas's first modeled account event. Attribute profit after the first breach to the full-window strategy report, not to a surviving account.
3. Carry evaluation passes into fresh funded runs from the next business day, using the original phase-split one-position policy. Replay under the same Access weekly add-on scenario for all books. The first window is day 14, then seven days after a payout, with consistency, minimum qualifying days and the profit split applied. Record actual eligible simulated requests of $100 cash, with the fee shown as a separate assumption. Confirm checkout pricing and account terms before treating cash after fees as an actual estimate. [Access rules](https://help.atlasfunded.com/access) · [Payout terms](https://help.atlasfunded.com/payouts)
4. Require zero observed breaches and better eligible payout cash versus the original book before advancing the candidate. Treat historical news coverage and execution as modeled inputs. Keep demo deployment separate from this research.

Run the vector builder with `python -m scripts.research.retained_structure`, the isolated runner with `-Expert RetainedStructureResearch -Mask 5 -Roster portfolio`, and the independent ledger checker with `python -m scripts.research.retained_structure_audit`. Add `-IncludeNewSetups` for the combined book. Keep the three stages on the same date window and audit each book's funded start from its own evaluation pass date.

## First native results

The model fit 114 after-cost outcomes from 103 days in 2024, using the first model's $200-per-lot training cost sensitivity. The 2025 and 2026 trading results below use the repository's standard cost overlay. Both periods used real MT5 ticks in the isolated local tester, with visual mode off. All evaluation starts were January 1. Both 2026 windows end October 31. No unexpected retained signals appeared in the candidate reconciliations.

| Window | Book | Eval date passed | Funded from | Funded trades | Funded net P&L | PF | Max funded equity drawdown | First $100 receipt |
|---|---|---|---|---:|---:|---:|---:|---|
| 2025 | Original | Apr 28 | Apr 29 | 80 | +$345.46 | 1.75 | 1.77% | Oct 28 |
| 2025 | AI enhanced | Jun 2 | Jun 3 | 48 | +$322.51 | 2.15 | 1.57% | Nov 14 |
| 2025 | AI plus both new setups | May 23 | May 26 | 146 | +$299.36 | 1.36 | 2.37% | Oct 28 |
| 2026 | Original | Mar 19 | Mar 20 | 59 | +$313.22 | 1.58 | 3.55% | Oct 19 |
| 2026 | AI enhanced | Mar 19 | Mar 20 | 53 | +$324.26 | 1.68 | 3.23% | Oct 13 |
| 2026 | AI plus both new setups | Mar 19 | Mar 20 | 148 | +$493.79 | 1.41 | 2.76% | Sep 17 |

Each funded run stayed active through its cutoff and produced one $100 simulated receipt under the weekly add-on scenario. Each book therefore produced $200 across two starts before account fees. Identical fee assumptions yield identical cash after fees. None of the three books demonstrated weekly withdrawals or improved total payout cash versus the original. The combined book improved the 2026 payout date by 32 calendar days.

| New setup within the combined funded book | 2025 after costs | 2026 after costs |
|---|---:|---:|
| Break and retest | +$50.73 across 49 trades, PF 1.18 | −$56.33 across 55 trades, PF 0.90 |
| Failed range break | −$91.75 across 54 trades, PF 0.71 | +$181.13 across 47 trades, PF 1.65 |

These are contributions inside the shared book. Both ideas changed sign across the two periods. Keep both in research. To advance a new candidate, freeze its entry conditions on older data and require stronger payout cash than the original under the same account fee, cost model and test windows. Preserve the independently measured first-payout timing as a secondary measure.

## Stability follow-up

Match the 2025 and 2026 native funded fills to the closed-candle signal, then split by trading direction, confirmed-trend alignment, UTC session, and volatility. Check the full funded window and the common May 26–October 31 interval. These are trade contributions inside a shared account, so the buckets show associations and can include portfolio selection effects. [Gold price discovery across sessions](https://onlinelibrary.wiley.com/doi/10.1002/fut.21775) · [Evidence on price behavior near FX support and resistance](https://www.newyorkfed.org/research/staff_reports/sr125)

| Setup | 2025 full funded | 2026 full funded |
|---|---:|---:|
| Retest in expanding volatility | −$31.05 across 10 trades | +$64.59 across 9 trades |
| Retest in ordinary volatility | +$81.78 across 39 trades | −$120.92 across 46 trades |
| Failed break against confirmed trend | −$90.57 across 46 trades | +$100.38 across 40 trades |
| Failed break aligned with confirmed trend | −$1.18 across 8 trades | +$80.75 across 7 trades |

The reversal persisted after matching calendar dates. On May 26–October 31, expanding-volatility retests contributed −$15.52 in 2025 and +$56.15 in 2026. Failed range breaks contributed −$54.55 and +$158.48 over the same calendar interval. That makes differences in the funded start dates an insufficient explanation for the observed reversal.

Freeze two changes using the 2025 diagnostics. Veto a retest when prior M15 ATR exceeds 1.25 times the median of the preceding 96 observations. For a failed break, require the very next candle to close deeper inside the original range with a body in the proposed direction. A gap or a close outside the range cancels the delayed entry. Keep the existing stops, targets, position rules, and Atlas replay. Compare both changes on top of the original priority and the AI selector. The 2026 rerun is a research comparison on previously reviewed data.

Run two removal checks on the AI portfolio. In one, allow only the revised retest. In the other, allow only the confirmed failed break. Freeze both from the same signal vectors and complete their funded continuation if they pass evaluation. That measures each leg's contribution to the account, including changes to which other signals were eligible while a position was open.

### 2026 replay with both changes

Both modified portfolios passed evaluation on March 19 and began funded replay on March 20, matching the calendar of the comparison books. All stayed active through October 31. Each row represents one independently simulated funded path with the same weekly payout scenario and one $100 receipt before fees.

| Book | Funded trades | Net after costs | PF | Equity drawdown | First receipt |
|---|---:|---:|---:|---:|---|
| Original rules | 59 | +$313.22 | 1.58 | 3.55% | Oct 19 |
| Market-structure AI | 53 | +$324.26 | 1.68 | 3.23% | Oct 13 |
| AI plus both earlier setups | 148 | +$493.79 | 1.41 | 2.76% | Sep 17 |
| Original plus both revised setups | 134 | +$426.02 | 1.37 | 2.33% | Sep 14 |
| AI plus both revised setups | 128 | +$437.05 | 1.40 | 2.60% | Sep 14 |

Both revisions advanced the receipt by three calendar days versus the earlier combined book, with lower P&L and the same eligible cash. Inside the revised AI book, the retest contributed −$17.83 and the confirmed failed break contributed +$110.55. The earlier AI combined book recorded −$56.33 and +$181.13 for those two legs respectively. The revised retest lost less, and the revised failed break earned less. Both changes can also affect which trades the shared account could take.

To reproduce the diagnostic inputs, run `python -m scripts.research.retained_structure_stability --prior-run <v2-results> --output-dir <stability-results>`. Use each generated CSV as the `-StructureFile` of the existing isolated MT5 runner with `-IncludeNewSetups` and a distinct attempt name. Keep visual mode off for this batch.

### 2026 one-setup comparisons

| Book | Funded trades | Net after costs | PF | Max equity drawdown | Modeled cash | First receipt |
|---|---:|---:|---:|---:|---:|---|
| AI plus volatility-filtered retest only | 115 | +$241.01 | 1.22 | 2.73% | $0 | None by cutoff |
| AI plus confirmed failed break only | 86 | +$519.45 | 1.84 | 2.75% | $100 | Sep 3 |

Both portfolios passed evaluation and stayed within the modeled breach limits. The confirmed failed break improved first-payout timing by 46 calendar days versus the original portfolio and 14 days versus the earlier AI combination. It produced the same one $100 receipt before fees. Dropping the retest from the revised AI portfolio improved 2026 P&L by $82.40 and brought the first payout forward by 11 calendar days. These are effects on the whole portfolio, including changes in which signals could trade while an earlier position was open.

The same confirmed-failed-break-only configuration passed the 2025 evaluation. Its first funded replay tried to open at the June 11 U.S. CPI release, which the native tester's older blackout list omitted. The independent audit stopped at that entry because it would require liquidation. Atlas classifies this as an automatic close and possible profit deduction, rather than an account breach. [Atlas news rule](https://help.atlasfunded.com/news-trading)

The funded research vectors now optionally share the same known news timestamps as the independent audit. They veto entries whose allowed window overlaps the five minutes before or after a known release. The original and corrected vectors are retained separately. The audit covers the project's historical calendar. Atlas applies the rule to all high-impact events, so the signed account's dashboard calendar is needed for live coverage.

| AI plus confirmed failed break with the shared funded news guard | Trades | Net after costs | PF | Max equity drawdown | Confirmed failed-break contribution | Modeled cash |
|---|---:|---:|---:|---:|---:|---|
| 2025 funded continuation | 82 | +$180.97 | 1.38 | 2.40% | −$116.88 | $0 by cutoff |
| 2026 funded continuation | 83 | +$561.35 | 2.00 | 2.26% | +$197.38 | $100 on Aug 20 |

Both survived to cutoff. At the 2025 cutoff, a best day of $59.51 required $297.53 in cycle profit under the 20% consistency check. The book had $180.97. The 2026 first receipt came 60 calendar days before the original portfolio's October 19 receipt. The candidate still paid only $100 across the two runs, compared with $200 for the original and the AI-only portfolio, before equal account fees. Keep it in research. Historical calendar coverage is partial, and the news guard changes entry selection as well as exposure to deductions.

The 2025 period informed the modification and 2026 had been reviewed in earlier experiments. Neither replay is fresh deployment evidence.
