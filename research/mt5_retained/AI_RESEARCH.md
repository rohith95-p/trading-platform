# Ultra Core AI trade selection

```mermaid
flowchart LR
    Quotes["Real MT5 quotes and closed bars"] --> Rules["Native strategy candidates"]
    Rules --> Features["Decision-time features and candidate record"]
    Features --> Selection["Frozen AI score and take or skip decision"]
    Selection --> Risk["Native risk, sizing and exposure checks"]
    Risk --> Orders["MT5 tester orders and exits"]
    Features --> Train["Offline label join and training"]
    Train --> Selection
    Orders --> Audit["Native reconciliation and Atlas replay"]
```

## Implementation plan

| Phase | Deliverable | Acceptance check |
|---|---|---|
| 1. Capture | Record all candidates after native time, news, and quote checks for Asian Range Filtered and London Momentum Tight. | The existing native and instrumented control runs reconcile deal by deal. Count simultaneous candidates and missing features. |
| 2. Train | Join to independently tested per-strategy fills by exact signal tick and direction. Fit a regularized logistic model offline. | Record training coverage and class counts. All closing outcomes precede the model's valid-from date. Unmatched setups stay unlabelled. |
| 3. Verify | Run the frozen model on later real ticks in local MT5, then reconcile model scores in Python. | Same test window, ticks, size, exits, and risk constraints in control and model runs. The model may select once or abstain per original decision block. |
| 4. Audit | Reconcile fills to the original bid/ask data and replay Atlas evaluation outcomes. Run cost stress and robustness checks before any account trial. | Publish profit factor, after-cost expectancy, realized and floating drawdown, missed winners, observed breaches, inactivity, and eligible payouts after fees where complete lifecycle evidence exists. |
| 5. Demo | Show native chart markers and real simulated deals. If shortlisted, use a separate Delta data set to demonstrate the same decision workflow. | The audience can inspect one real changed decision and see what was measured. A model trained on gold provides no performance evidence for Delta contracts. |
| 6. Shadow | Score live candidates using an isolated observer and journal the decisions. Require manual sign-off before changing any demo order path. | Validate stale-input and restart cases, the published Atlas terms applicable to the intended account, and model fallback behavior. |

## Implemented research path

`RetainedAiResearch.mq5` includes the native strategy, execution, and risk code through a tester-only build flag. An empty `AIModelFile` retains fixed priority and writes a candidate ledger. A valid frozen file adds selection by expected net return. The model cannot place orders directly or bypass the existing order and position checks. A score at or below the threshold consumes the decision block without opening a position. The pinned December EA and the standard tester compile without the AI path.

The first model uses five features available at decision time. They describe the strategy leg, spread relative to ATR, ATR relative to price, and the candle body and recent price change in the direction of the proposed trade. The target is whether the setup closed positive after the selected cost overlay. The forecast converts that probability to expected net return per unit of initial risk using win and nonwin payoffs learned from the same training data.

No cloud model or language model is needed. The trainer uses NumPy and SciPy from the project environment. The portable model carries its feature schema and earliest valid prediction date. Unavailable features or a score below the threshold cause abstention. Missing model data or an incompatible schema fails initialization.

### Frozen first comparison

- Use the two-strategy mask `5` on the project’s archived Exness XAUUSD bid/ask ticks at M15. Run instrumented control mode before supplying a model.
- Train on the 2024 control candidate capture and the two 2024 standalone evaluation trade ledgers. Use the documented 100-ounce contract and a separate $200-per-lot round-trip cost sensitivity assumption, equal to $4 on the 0.02-lot evaluation order. Final trading comparisons use the repository's standard cost overlay and native terminal charges separately.
- Freeze the minimum expected return at `0 R` and prevent scoring before January 1, 2025. The first training run matched 115 candidates to independent fills across 104 decision days. It had 40 positive labels and 75 nonpositive labels after the stated cost assumption.
- Check 2025 and January through October 2026 separately. These periods were excluded from model training and have been used in prior portfolio research. A fresh forward shadow interval is still required for deployment evidence.
- Native control capture matched 230, 228, and 154 original deals in 2024, 2025, and January–October 2026 respectively. The controls recorded zero simultaneous candidates. This roster primarily tests take-or-skip decisions. A later same-time ranking demo needs an appropriate candidate set and matching data.
- Reject the early 2022 test on this portable terminal. Its native report showed 16% real ticks. Keep that year out of the comparison until a terminal with the complete archive is available.

### First result

The native AI visualizations completed on both test periods. MT5 and Python agreed on all 194 scored candidates, within `7e-16 R`. The January visual smoke test scored seven setups and selected one. That trade lost $13.89 at native charges, providing a recorded example of the mechanism operating in MT5.

| Test window | Selector | Trades | Net after standard costs | Profit factor | Modeled Atlas evaluation |
|---|---|---:|---:|---:|---|
| 2025 | Fixed priority | 114 | +$914.93 | 1.75 | Passed |
| 2025 | AI | 13 | +$287.81 | 2.41 | Inactivity breach on February 26 |
| January–October 2026 | Fixed priority | 77 | +$994.52 | 1.68 | Passed |
| January–October 2026 | AI | 26 | +$495.52 | 1.83 | Inactivity breach on March 13 |

Net results in the table describe the full trading window. The evaluation outcome stops at the first modeled terminal event. The AI abstained on 104 of 117 candidates in 2025 and 51 of 77 in 2026. It excluded 47 profitable baseline trades in 2025 and 24 in 2026. Both AI runs failed qualification and produced zero modeled withdrawals. No funded continuation was started for this model.

The Techfest demonstration can show versioned AI selection, reproducible native scores, and an account-level test that detects a failure a profit-factor ranking would miss. Treat optimization of coverage and account results as new research. Choose the candidate and threshold on earlier data, freeze them, and reserve fresh data for validation.

## Running the research

From the repository root, run `run_tester.ps1` with `-Expert RetainedAiResearch -Roster portfolio -Mask 5 -Policy phase_split`. Supply the isolated terminal and year. Use `-Compile` after source changes and `-Visual` for charted verification. Visual mode shows the ATR pane, proposed selections and abstentions, and MT5's native execution markers. The tester's proposed selection is recorded before the subsequent account checks.

1. Run without `-AIModelFile` and pass the original deals, control deals, and control candidate CSV to `python -m scripts.research.retained_ai verify-baseline`.
2. Run `python -m scripts.research.retained_ai fit` with the captured candidate CSVs, independent per-strategy trade CSVs, contract size, cost assumption, and `--valid-from`. The command refuses to overwrite a model file.
3. Copy the frozen CSV to the local MT5 `Terminal/Common/Files` directory. Run the identical test with `-AIModelFile` set to its filename. Verify decisions with `python -m scripts.research.retained_ai verify-scores`.
4. Run `python -m scripts.research.retained_ai_audit` with the control and AI report stems, the model file, and the shared UTC period. Preserve the native receipts and the audit JSON as evidence. Evaluation-only runs cannot establish withdrawal eligibility. Funded continuation requires its own validated account run and payout audit.

Keep the admission bar at PF at least 1.30, positive after-cost expectancy, zero observed breaches in qualifying runs, resilience to removing the best trade, and a clearly labeled payout record through the funded phase. Reuse the repository's existing risk and multiple-testing metrics before advancing to shadow or demo selection. For market-structure research, predefine causal confirmed swings, range breaks, and volatility regimes before fitting a new model. Preserve the original comparison as a control.
