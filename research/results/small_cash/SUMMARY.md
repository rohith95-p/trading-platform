# XAUUSD on $100 and the separate Atlas portfolio

Native MT5, 0.01 lot, 1:100 leverage, archived Exness bid/ask ticks. The common window is January–December 2025 and January–October 2026. Each account starts fresh. The extra-cost column is a sensitivity calculation on the same fills.

## $100 native results

| Year | Book and exit | Trades | Peak open | MT5 net USD | PF | Max relative equity DD (USD at that peak) | Net with extra $0.10/trade |
|---|---|---:|---:|---:|---:|---:|---:|
| 2025 | Luna EX5, research risk preset | 2 | 1 | +0.10 | 1.05 | 2.51% (2.58) | -0.10 |
| 2025 | Portfolios 1 + 2, original stops | 0 | 0 | +0.00 | n/a | 0.00% (0.00) | +0.00 |
| 2025 | Portfolios 1 + 2, fixed exits | 118 | 1 | -29.57 | 0.58 | 30.19% (30.46) | -41.37 |
| 2025 | Portfolios 1 + 2, trailing | 264 | 1 | -16.66 | 0.87 | 21.40% (22.68) | -43.06 |
| 2025 | Portfolios 1 + 2, trailing and $5 guard | 17 | 1 | -0.62 | 0.92 | 4.09% (4.24) | -2.32 |
| 2025 | Portfolio 2, original stops | 0 | 0 | +0.00 | n/a | 0.00% (0.00) | +0.00 |
| 2025 | Portfolio 2, fixed exits | 127 | 1 | -29.16 | 0.61 | 30.37% (30.90) | -41.86 |
| 2025 | Portfolio 2, trailing | 206 | 1 | -11.86 | 0.88 | 27.72% (28.47) | -32.46 |
| 2025 | Portfolio 2, trailing and $5 guard | 31 | 1 | -1.36 | 0.91 | 3.94% (4.05) | -4.46 |
| 2025 | Luna recorded basket starts, fixed exits | 234 | 1 | -19.15 | 0.87 | 28.53% (29.98) | -42.55 |
| 2025 | Luna recorded basket starts, trailing | 236 | 1 | -39.89 | 0.67 | 44.13% (45.82) | -63.49 |
| 2025 | Luna recorded basket starts, trailing and $5 guard | 31 | 1 | -0.71 | 0.95 | 4.38% (4.55) | -3.81 |
| 2026 | Luna EX5, research risk preset | 1 | 1 | -6.27 | 0.00 | 6.27% (6.27) | -6.37 |
| 2026 | Portfolios 1 + 2, original stops | 0 | 0 | +0.00 | n/a | 0.00% (0.00) | +0.00 |
| 2026 | Portfolios 1 + 2, fixed exits | 147 | 1 | -27.28 | 0.71 | 30.42% (31.80) | -41.98 |
| 2026 | Portfolios 1 + 2, trailing | 158 | 1 | -26.15 | 0.70 | 30.28% (32.07) | -41.95 |
| 2026 | Portfolios 1 + 2, trailing and $5 guard | 18 | 1 | -1.59 | 0.83 | 4.64% (4.79) | -3.39 |
| 2026 | Portfolio 2, original stops | 0 | 0 | +0.00 | n/a | 0.00% (0.00) | +0.00 |
| 2026 | Portfolio 2, fixed exits | 91 | 1 | -30.07 | 0.49 | 30.14% (30.17) | -39.17 |
| 2026 | Portfolio 2, trailing | 164 | 1 | -25.25 | 0.72 | 29.10% (30.62) | -41.65 |
| 2026 | Portfolio 2, trailing and $5 guard | 18 | 1 | +0.82 | 1.10 | 4.19% (4.41) | -0.98 |
| 2026 | Luna recorded basket starts, fixed exits | 157 | 1 | -44.11 | 0.56 | 46.79% (46.79) | -59.81 |
| 2026 | Luna recorded basket starts, trailing | 178 | 1 | -33.38 | 0.63 | 37.83% (37.83) | -51.18 |
| 2026 | Luna recorded basket starts, trailing and $5 guard | 5 | 1 | -4.70 | 0.00 | 4.70% (4.70) | -5.20 |

Original portfolio stops trade only when the loss at the stop plus a $0.10 allowance fits 1% of equity, capped at $1. Tight stops round down to an executable tick. Portfolio tight-stop tests target twice the stop distance. Trailing activates after a $1 favorable gold move and trails by $0.50. The five-dollar guard checks remaining headroom before entry and closes open exposure if the equity drop from its peak reaches $5. It can leave the book idle. Guarded Portfolio 2 last traded on March 6 in 2025 and February 20 in 2026. Its 2026 gain of $0.82 on 18 trades becomes a $0.98 loss if each round trip costs an additional $0.10.

The compiled Luna uses its own exits. Its separate trailing comparison replays only the first entry of original recorded baskets, skips grid additions, and closes on the basket-flat notification or the research stop. The binary and the basket replay are different experiments.

Native Luna January cap probes used one, two and three permitted positions. All six probes reached a peak of one. The one-position full-year accounts also finished flat. The portfolio books with a three-position limit also peaked at one or zero.

## $5,000 Atlas Access research

| Year | Portfolio | Funded net after modeled trading costs | PF | Max equity DD | Longest entry gap | Withdrawal months / observed | Modeled cash before account fees |
|---|---|---:|---:|---:|---:|---:|---:|
| 2025 | Baseline plus absorption | 457.36 | 1.37 | 3.35% | 3.74 days | 2025-09 / 8 months | $100.00 |
| 2025 | Combined baseline | 441.50 | 1.36 | 3.36% | 3.74 days | 2025-10 / 8 months | $100.00 |
| 2025 | Baseline plus spread recovery | 441.50 | 1.36 | 3.36% | 3.74 days | 2025-10 / 8 months | $100.00 |
| 2026 | Baseline plus absorption | 481.21 | 1.28 | 3.39% | 5.38 days | 2026-09 / 8 months | $100.00 |
| 2026 | Combined baseline | 478.36 | 1.28 | 3.44% | 5.38 days | 2026-09 / 8 months | $100.00 |
| 2026 | Baseline plus spread recovery | 478.36 | 1.28 | 3.44% | 5.38 days | 2026-09 / 8 months | $100.00 |

The candidate looks for unusually high tick activity in a compressed 15-minute range, with a close toward the opposite end of the preceding hour’s move. It uses only completed bars and adds signals to empty baseline decision blocks. Both modeled funded accounts remained active. The addition moved the 2025 payout from October 6 to September 8. In 2026 the replacement trade lost $23.82 and displaced a $26.67 loss. Neither year had an extra withdrawal. The separate spread-recovery signal produced only two candidate blocks per year. Its funded P&L and withdrawals matched the baseline in both years.

The standard Access schedule used here opens after 28 days and repeats every 14 days. The account simulator covers selected historical USD announcements. Complete historical news compliance and actual cash receipts remain unverified. [Atlas Access rules](https://help.atlasfunded.com/access)
