# Long-only candidates — 2026-11-24

Model: **LambdaRank walk-forward (classic factors)**<br>
Universe: 803 names, 503 members at as-of<br>
Rule: top 20 equal-weight, rebalance every 21 trading days, 5.0 bps turnover cost.<br>
Backtest window: 2013-09-03 → 2026-11-24.

## Backtest

| Strategy | Ann | Vol | Sharpe | Max DD |
|---|---:|---:|---:|---:|
| Top 20 long-only | 7.21% | 30.97% | 0.23 | -52.37% |
| Equal-weight index | 7.92% | 15.49% | 0.51 | -35.32% |

Delisting adjustment: **194 unpriceable index exits** are charged as total losses (benchmark drag -2.93% annualized). Pre-drag strategy Sharpe: **0.33**.

Excess annual return: **-0.71%**

Monthly hit rate vs benchmark: **42.8%**

Mean IC: **-0.0046** (median -0.0094)

Avg positions: **20.0** · annual turnover: **15.8x**

## Candidates

| # | Ticker | Score |
|---:|---|---:|
| 1 | MPC | 1.3422 |
| 2 | FLEX | 1.3179 |
| 3 | VRT | 1.3012 |
| 4 | COHR | 1.2173 |
| 5 | LRCX | 1.0284 |
| 6 | MPWR | 0.8902 |
| 7 | CVNA | 0.8799 |
| 8 | P | 0.8689 |
| 9 | STX | 0.8474 |
| 10 | WDC | 0.8220 |
| 11 | SMCI | 0.7834 |
| 12 | MRVL | 0.7823 |
| 13 | AMAT | 0.7778 |
| 14 | HPE | 0.7725 |
| 15 | COIN | 0.7369 |
| 16 | CRL | 0.7148 |
| 17 | MOS | 0.7106 |
| 18 | VLO | 0.7082 |
| 19 | APP | 0.6919 |
| 20 | MRNA | 0.6908 |

## Caveat

These are research candidates from a point-in-time walk-forward model, not investment advice. Scores are the latest walk-forward fold and may lag the panel end. The long-only result must beat the benchmark out of sample after costs before it is presented as a buy list.
