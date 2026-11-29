# Ultra Core project audit and completion

**Status as of November 22, 2026:** research and demo infrastructure are available. Funded deployment and weekly payout qualification are open. The local audit covered the source tree, runtime entry points, broker order handling, account rules, data and research reports, test and deployment tooling, and observability. It inventoried 2,104 Git-indexed paths, including 90 under `src/`, 169 under `scripts/` and 73 under `tests/`. Most indexed paths are recorded research outputs. The review checked representative execution paths and failure modes. Production qualification requires evidence from the running account and trade path.

## System rankings

Scores use a ten-point engineering scale. A 9 has strong reproducible evidence and low remaining risk. A 7 works within evidenced bounds. A 5 has a significant unresolved defect or missing operational evidence. A 3 lacks the evidence needed for its stated objective. The table ranks the local checkout after the audit fixes. The equal-weight mean is **6.6/10**.

| Rank | System | Score | Evidence and remaining work |
| ---: | --- | ---: | --- |
| 1 | Native MT5 tester and reconciliation | 8.5 | Native order reports, exports and Exness bid/ask replay reconcile results. Keep the source, exact tick count and phase assumptions with each experiment. Verify venue-specific fills against a future Atlas account. |
| 2 | Tests and CI | 8.0 | The clean Python suite, config checks and Git provenance checks work. CI covers mocked terminal behavior. Native Windows execution and disconnect recovery need their own release gate. |
| 3 | Dependency setup | 8.0 | Pinned dependencies install cleanly under Python 3.11. The existing virtual environment has a `realtime`/ `websockets` conflict outside the project requirements. Keep reproducible tests in a clean environment. |
| 4 | Historical data and coverage checks | 8.0 | Verified tick coverage and an explicit holdout fence support replay. Exact historical Atlas execution cost and restricted-event coverage are incomplete. |
| 5 | Research records and statistics | 7.5 | The registry has 32 verified ancestor relationships, 13 weak historical records and zero failures in compatibility mode. Reports include ablation and cost stress. Research-wide multiple-testing coverage is incomplete. |
| 6 | Repository layout and documentation | 7.0 | Core, strategies, Atlas logic and research have clear homes. The project has several dated workflows and large evidence folders. The older operations docs and native demo docs describe distinct entry points. |
| 7 | Python backtesting and reports | 7.0 | M1, causality and coverage checks serve research. The 447-line engine `run()` method carries several responsibilities. Native MT5 supplies the execution benchmark. |
| 8 | Quotes and forward observer | 7.0 | The observer validates clock, data availability and ordered bid/ask capture. Broker calendar and missing-exposure intervals still need reconciliation. |
| 9 | Telegram and trade journals | 7.0 | Confirmed broker deals, attempt events and delivery acknowledgements are recorded. The audit hardened malformed rows and retry confirmation. Venue-wide uptime is a separate dependency. |
| 10 | Sizing, trade veto and kill switch | 7.0 | Fail-closed behavior on missing broker data and a broken enabled calendar, plus corrected XAUUSD stop-risk reporting. Broker-native order margin checks and failover drills remain release work. |
| 11 | Python trading loop and order execution | 6.5 | Missing or ambiguous acknowledgements now stop submissions and require reconciliation. A crash between sending and recording the outcome still needs a durable pre-send intent journal. The 204-line order flow and 338-line scan loop concentrate several responsibilities. |
| 12 | Native demo EA and recovery | 6.5 | Verified demo identity, scheduled cutoff, and numbered breach/retry records. Weekend launch was verified previously. The deployed run still needs fills and an end-to-end reconciliation drill. Restart after activity requires reconciliation. |
| 13 | VPS deployment and rollback | 6.5 | The active demo has a pinned Git deployment. Release staging has integrity checks. A targeted terminal restart and state-preserving rollback have yet to be exercised on the active path. |
| 14 | Account boundaries and credentials | 6.5 | Demo identity binding and test alert isolation are present. No credential files matched the tracked-file check. Full secret-history, service recovery and broker permissions reviews remain outside that check. |
| 15 | Atlas funded rule parity | 5.0 | The newer research ledger and native audit model 20% lifetime best-day consistency. The older runtime JSON still carries 40% and older phase assumptions. Verify the signed terms and migrate the bound state before using the Python funded runtime. [Current Access rules](https://help.atlasfunded.com/access) · [Consistency calculation](https://help.atlasfunded.com/consistency) |
| 16 | After-cost strategy edge | 3.0 | The retained pair earned research and demo candidacy. 2022–24 payouts were zero. The new opening-range screen failed PF and inactivity. Current candidates need independent evidence across regimes and cost scenarios. |
| 17 | Weekly payout economics | 3.0 | The Weekly Payout replay produced the same two modeled $100 receipts as standard Access, 356 days apart. No actual payouts. [Local weekly replay](../research/results/source_screen_2026-11-21/report.md) |

## Local corrections

- Retry market entries only on explicit price rejections. Missing replies, timeouts, placed or partial orders, and unfamiliar codes stop submissions. A new handler consults the persisted halt. A known broker rejection ends its attempt without consuming retry slots. Exposure reads that fail block entries, and retries require a valid new quote. The trade record uses the confirmed fill price where MT5 supplies it. [MT5 return codes](https://www.mql5.com/en/docs/constants/errorswarnings/enum_trade_return_codes)
- The handler rechecks the halt and measurement-only gates before every send, including after requote backoff. An unresolved order holds entries until an operator clears the matching persisted halt after broker reconciliation. If the halt write fails, the current handler stays blocked and recovery requires broker reconciliation before restart.
- A permanent halt supersedes a timed halt and keeps the previous reason. An unreadable or invalid calendar override blocks the enabled news veto, even after an informational lookup fell back to the bundled calendar. Gold sizing rejects a nonfinite balance, and the risk display uses ounces per lot.
- Telegram validates EA status and attempt data. An incomplete CSV row can be observed during a write. The sender continues polling and confirms a fresh attempt only once the running EA reports that attempt number or a later one.
- Alternate MT5 research experts use separate result filenames. The opening-range report now specifies the first observed tick rule exercised in the original test. The original fills and rejection decision still apply. [Source screen](../research/results/source_screen_2026-11-21/report.md)

The corrections preserve the selected strategies, lot-size settings, stops, targets, sessions, Atlas thresholds, and forward test dates. They are local changes. The VPS continues its pinned November 21–December 15 demo.

## Verification

- The audited Python 3.11.9 environment passed `pip check` and **860 non-live tests**, including broker-response, halt recovery, invalid calendar and Telegram regressions.
- MetaEditor compiled `RetainedAtlas`, `DecemberAccessDemo` and the local `GoldNYInitialBalance` experiment with zero errors and warnings. The PowerShell launch scripts parsed successfully.
- The review follow-up parsed the MT5 runner and verified separate output names for the retained and opening-range experts. The source report correction preserves the original native test.
- The research provenance check reported 32 verified, 13 weak and zero failed records in compatibility mode. The November 21 opening-range comparison is exploratory.

## Completion gates

| Gate | Status |
| --- | --- |
| Source inventory and reproducible dependency installation | Verified |
| Python regression suite and configuration integrity | Verified |
| Native tester compilation and retained-order evidence | Verified |
| Recorded research provenance check | Verified in compatibility mode. Legacy weak records remain identified. |
| VPS demo activation and Telegram delivery | Previously verified at startup before any broker fills. |
| First prospective order-to-deal-to-notification reconciliation and cutoff report | Open |
| Crash/restart recovery, durable submission intent and rollback drill | Open |
| Signed Atlas rules, contract and historical event/cost qualification | Open |
| Cost-robust after-fee edge on untouched data | Open |
| Weekly payouts on matched starts with zero observed breaches | Open |

**Five of ten checkpoints have evidence.** The remaining five determine whether a release is suitable for funded use. Two retrospective modeled $100 receipts on one continuous path do not meet the weekly payout objective. Priority goes to the active demo reconciliation, durable order recovery and authoritative rule/contract binding before any funded launch.

## CodeRabbit

The official CodeRabbit extension for VS Code is installed at version 0.26.2. The shell policy blocked the native CLI installer step. The Codex plugin search returned no CodeRabbit result. The audit findings above come from local source review and tests. A CodeRabbit review requires account sign-in. [Official installation options](https://docs.coderabbit.ai/ide/install)
