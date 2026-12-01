# SPY 200-day market regime switch

Protocol `spy-200d-momentum-lowvol-switch-v1`; 128 scored PIT folds (2016-02-02 → 2026-09-11); top 20 of 100 names.

Rule fixed before evaluation: when SPY is above its trailing 200-session average, select the top momentum basket; otherwise select the low-volatility basket. The strategy stays fully invested. Costs are charged on long-basket turnover at 10/25 bps.

## Regime activity

| Split | Folds | Risk-on | Risk-off |
|---|---:|---:|---:|
| development | 71 | 64 | 7 |
| validation | 24 | 15 | 9 |
| holdout | 33 | 30 | 3 |
| all | 128 | 109 | 19 |

## Matched portfolio comparison

Difference is regime switch minus always-on momentum on identical dates.
| Split | Regime net CAGR | Sharpe | Max DD | vs momentum/mo (95% CI; p+) |
|---|---:|---:|---:|---:|
| development | +17.39% | +0.91 | -18.59% | -0.05% ([-0.18%, +0.03%]; p+ 0.836) |
| validation | +0.24% | +0.09 | -22.03% | -0.48% ([-1.07%, +0.08%]; p+ 0.945) |
| holdout | +25.65% | +0.98 | -23.00% | -0.47% ([-1.24%, +0.00%]; p+ 0.937) |
| all | +15.98% | +0.81 | -28.36% | -0.24% ([-0.51%, -0.02%]; p+ 0.967) |

## Holdout details

| Model | Net CAGR | Net Sharpe | Max drawdown | Alpha t | DSR |
|---|---:|---:|---:|---:|---:|
| Always-on momentum | +32.74% | +1.19 | -20.52% | +0.11 | 0.086 |
| Always-on low volatility | +10.17% | +1.18 | -4.16% | +0.72 | 0.000 |
| Always-on low downside frequency | +36.93% | +1.88 | -11.07% | +0.81 | 0.261 |
| SPY 200-day regime switch | +25.65% | +0.98 | -23.00% | -0.97 | 0.028 |

## Caveats

This is one fixed, literature-standard trend gate, not a parameter search. The historical holdout has already been inspected; treat its result as exploratory. It is a risk-allocation alternative, not evidence that the lead-lag graph works.
