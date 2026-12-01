# Competitive audit — sleeve-momentum switch

Protocol `competitive-audit-v1` · generated 2026-11-29T23:10:56+00:00 · data through 2026-10-02.

## 1. Recent completed 252-session tranches

These are the last five completed calendar-year tranches (≈252 sessions) plus 2026 YTD. They are a recent holdout, not a forward test.

| Tranche | Switch | Method baseline | SPY |
|---|---:|---:|---:|
| 2021 | +24.8% | +15.9% | +18.3% |
| 2022 | +11.1% | +0.1% | -9.7% |
| 2023 | +27.6% | +29.7% | +19.3% |
| 2024 | +18.7% | +17.7% | +22.2% |
| 2025 | +32.9% | +31.7% | +13.1% |
| 2026 | +29.2% | +25.6% | +12.5% |

## 1b. Recent 252-session windows ending on dates that have passed

Each row walks back 365 calendar days from the end date and compounds the grid inside the window. This is a recent holdout, not a forward test.

| End | Switch | Final | SPY |
|---|---:|---:|---:|
| **quarterly ends** | | | |
| 2025-09-30 | +19.5% | +22.9% | +12.8% |
| 2025-12-31 | +32.9% | +31.7% | +13.1% |
| 2026-03-31 | +41.2% | +39.8% | +26.6% |
| 2026-06-30 | +47.8% | +41.6% | +19.1% |
| 2026-09-30 | +49.8% | +37.6% | +16.0% |
| **weekly ends** | | | |
| 2026-09-03 | +53.3% | +40.8% | +17.4% |
| 2026-09-11 | +51.7% | +39.5% | +17.1% |
| 2026-09-18 | +49.5% | +37.7% | +16.9% |
| 2026-09-25 | +49.6% | +37.4% | +16.9% |
| 2026-10-02 | +49.2% | +37.0% | +15.4% |

Across all **23 quarterly 252-session windows** since 2021: switch positive **21/23**, beats SPY **21/23**, beats the method baseline **13/23**. Mean +27.2%, median +24.8%, range -1.4% to +61.8%. Overlapping windows, so this is consistency evidence, not independent trials.

## 2. Same-grid benchmarks

All rows use the same five-offset 21-session grid. Switch and final are net of 20 bps; the benchmarks are gross. This is a directional read, not a full institutional backtest.

| Method | Final $10k | Sharpe | Avg maxDD | Δ vs switch |
|---|---:|---:|---:|---:|
| Sleeve switch | $106,475 | 1.06 | -26.3% | +0 |
| Method baseline | $71,156 | 0.87 | -29.5% | -35,319 |
| SPY | $37,831 | 0.85 | -23.9% | -68,644 |
| 60/40 | $23,327 | 0.77 | -22.1% | -83,148 |
| risk parity | $18,824 | 0.61 | -24.3% | -87,651 |
| SPY 200d trend | $26,491 | 0.82 | -18.4% | -79,984 |
| vol-target SPY 10% | $22,687 | 0.77 | -15.9% | -83,789 |
| MTUM momentum ETF | $40,706 | 0.78 | -28.3% | -65,769 |

## 3. Factor attribution

OLS on 21-session switch returns, Newey-West lags 5, n=613, R²=0.65.

| Term | Beta | t |
|---|---:|---:|
| alpha | +0.009 | +4.72 |
| market | +1.167 | +17.06 |
| momentum | -0.045 | -0.50 |
| value | +0.501 | +5.96 |
| quality | +0.301 | +1.31 |
| size | +0.091 | +1.18 |
| low-vol | +0.137 | +1.10 |

Annualized alpha: **+9.1%**, alpha t +4.72. Interpretation: the intercept is about +0.9% per 21 sessions. Market beta 1.17 means the switch is a long-equity strategy, not market-neutral. Value beta 0.50 (t +5.96) is the main non-market exposure; momentum is not significant (t -0.50). R² 0.65 leaves 35% unexplained. Caveat: ETF factor proxies, overlapping 21-session returns and a post-hoc rule.

## 4. Turnover and capacity

- Switches: 125 over 517 gap dates (10.3/year).
- Approximate full-basket equivalent: 103 names/year.
- Current 10-name basket ADV: $32,302M (median $1,200M).
- One-day capacity at 1% / 5% participation: $323M / $1,615M.
- Days to trade $10M / $50M at 10% participation: 0.003 / 0.015.

Capacity read: the current 10-name basket trades about $32B/day in total. At 1% participation, one day of trading can absorb about $323M; a $50M trade is roughly 1.5% of one day at 10% participation. That is ample for a $10–100M book. At $500M+ the 10-name concentration, weekly turnover and market impact become binding. The basket is current-liquid; historical baskets may be smaller or less liquid.

## 5. Forward tranche plan

A 252-session *forward* tranche cannot be scored today. The next five weekly starts are 2026-11-27, 2026-12-04, 2026-12-11, 2026-12-18 and 2026-12-25; each settles 252 sessions later (roughly November-December 2027). Record them now. The last five completed annual tranches above are the nearest available completed substitute.

## Read

The last five completed annual tranches are all positive for the switch (5/5), and the switch beats SPY in 4/5. The five 252-session windows ending on the most recent quarter-ends are also all positive (5/5), beat SPY 5/5, and beat the method baseline 4/5. On the same grid it is $106,475 vs $37,831 for SPY and $71,156 for the method baseline. The factor regression shows annualized alpha +9.1% with an alpha t of +4.72; the market beta is 1.17 and the value loading is 0.50, so it is not a pure momentum or market proxy. Capacity is ample for a small book ($323M at 1% one-day participation) but not institutional-scale. The honest conclusion: strong in-sample and recent-holdout evidence, not a validated institutional strategy; the next step is the five forward tranches and a live cost/capacity check.

## Caveats

- The five-offset grid is not a fully invested daily portfolio; benchmark comparisons are directional.
- The factor proxies are ETFs, not the canonical Fama-French factors.
- The switch is a post-hoc rule; the recent tranches are a holdout in time, not a clean forward test.
