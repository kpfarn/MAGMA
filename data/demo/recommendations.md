# Long-only candidates — 2026-10-23

Model: **LambdaRank walk-forward (classic factors)**<br>
Universe: 592 names, 493 members at as-of<br>
Rule: top 20 equal-weight, rebalance every 21 trading days, 5.0 bps turnover cost.<br>
Backtest window: 2013-10-02 → 2026-10-23.

## Backtest

| Strategy | Ann | Vol | Sharpe | Max DD |
|---|---:|---:|---:|---:|
| Top 20 long-only | 5.20% | 26.65% | 0.20 | -47.29% |
| Equal-weight index | 7.20% | 15.27% | 0.47 | -34.74% |

Delisting adjustment: **219 unpriceable index exits** are charged as total losses (benchmark drag -5.59% annualized). Pre-drag strategy Sharpe: **0.36**.

Excess annual return: **-2.00%**

Monthly hit rate vs benchmark: **49.7%**

Mean IC: **-0.0004** (median -0.0028)

Avg positions: **20.0** · annual turnover: **16.0x**

## Candidates

| # | Ticker | Score |
|---:|---|---:|
| 1 | MU | 0.8911 |
| 2 | META | 0.4877 |
| 3 | MPC | 0.1783 |
| 4 | AMD | 0.0124 |
| 5 | VLO | -0.0499 |
| 6 | AMZN | -0.0817 |
| 7 | IQV | -0.0939 |
| 8 | NTAP | -0.0993 |
| 9 | HPE | -0.1225 |
| 10 | MRVL | -0.1275 |
| 11 | VEEV | -0.1275 |
| 12 | WDAY | -0.1372 |
| 13 | AMAT | -0.1458 |
| 14 | LITE | -0.1509 |
| 15 | MSFT | -0.1630 |
| 16 | NVDA | -0.1647 |
| 17 | HOOD | -0.1711 |
| 18 | CHTR | -0.1988 |
| 19 | ZTS | -0.1988 |
| 20 | PANW | -0.1992 |

## Caveat

These are research candidates from a point-in-time walk-forward model, not investment advice. Scores are the latest walk-forward fold and may lag the panel end. The long-only result must beat the benchmark out of sample after costs before it is presented as a buy list.
