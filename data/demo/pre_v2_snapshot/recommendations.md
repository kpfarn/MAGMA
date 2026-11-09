# Long-only candidates — 2026-10-12

Model: **LambdaRank walk-forward (classic factors)**  
Universe: 592 names, 491 members at as-of  
Rule: top 20 equal-weight, rebalance every 21 trading days, 5.0 bps turnover cost.  
Backtest window: 2013-10-02 → 2026-10-20.

## Backtest

| Strategy | Ann | Vol | Sharpe | Max DD |
|---|---:|---:|---:|---:|
| Top 20 long-only | 10.36% | 26.24% | 0.39 | -49.66% |
| Equal-weight index | 10.66% | 15.10% | 0.71 | -34.53% |

Delisting adjustment: **223 unpriceable index exits** are charged as total losses (benchmark drag -2.52% annualized). Pre-drag strategy Sharpe: **0.42**.

Excess annual return: **-0.30%**

Monthly hit rate vs benchmark: **50.3%**

Mean IC: **-0.0006** (median -0.0014)

Avg positions: **20.0** · annual turnover: **15.5x**

## Candidates

| # | Ticker | Score |
|---:|---|---:|
| 1 | FIX | 1.2643 |
| 2 | HPQ | 1.1097 |
| 3 | LITE | 0.9728 |
| 4 | COHR | 0.9477 |
| 5 | AXON | 0.9420 |
| 6 | LRCX | 0.9406 |
| 7 | TER | 0.9348 |
| 8 | GLW | 0.8890 |
| 9 | CHRW | 0.8223 |
| 10 | MRNA | 0.8082 |
| 11 | FICO | 0.8034 |
| 12 | CRWD | 0.7664 |
| 13 | VLO | 0.7619 |
| 14 | IT | 0.7435 |
| 15 | APP | 0.7180 |
| 16 | MPC | 0.7085 |
| 17 | CMG | 0.6869 |
| 18 | NRG | 0.6852 |
| 19 | WDC | 0.6796 |
| 20 | MRVL | 0.6747 |

## Caveat

These are research candidates from a point-in-time walk-forward model, not investment advice. Scores are the latest walk-forward fold and may lag the panel end. The long-only result must beat the benchmark out of sample after costs before it is presented as a buy list.
