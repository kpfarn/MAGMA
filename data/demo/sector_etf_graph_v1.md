# Sector ETF exposure graph v1

Protocol `sector-etf-exposure-graph-v1`; 128 scored folds (2016-02-02 → 2026-09-11), up to 100 PIT names.
ETF factor history through 2026-11-06; ETF prices are adjusted closes and all model features are trailing-only.

## Fixed architecture

- Sector ETF nodes are SPDR sector funds; positive trailing ridge exposures form ETF→stock links. This avoids backfilling current sector labels.
- Stocks sharing sector ETF exposure form a sparse top-three peer projection.
- Node features include ETF momentum, relative sector momentum, peer residual momentum, factor exposure, and the same baseline signals.
- The return stack is walk-forward; its comparator uses the identical momentum/defensive baseline with the sector-graph residual omitted.
- Same PIT universe, 126-session feature window, 21-session outcome, top-20 long-only portfolio, and long-turnover costs.

## Paired results

Difference is graph stack minus its matched baseline-only control. The holdout is already inspected by prior graph experiments, so it is exploratory.

| Split | Folds | Baseline vs momentum/mo | Sector graph vs momentum/mo | Graph increment/mo (95% CI; p+) |
|---|---:|---:|---:|---:|
| development | 71 | +0.32% (p 0.047) | -0.13% (p 0.768) | -0.45% ([-0.82%, -0.10%]; p+ 0.993) |
| validation | 24 | -0.35% (p 0.730) | -0.10% (p 0.655) | +0.24% ([-0.55%, +1.04%]; p+ 0.292) |
| holdout | 33 | +1.32% (p 0.001) | +0.53% (p 0.118) | -0.79% ([-1.21%, -0.40%]; p+ 1.000) |
| all | 128 | +0.45% (p 0.027) | +0.04% (p 0.396) | -0.41% ([-0.73%, -0.07%]; p+ 0.994) |

## Portfolio diagnostics

| Model | Holdout net CAGR | Net Sharpe | Max drawdown | Style alpha t | DSR |
|---|---:|---:|---:|---:|---:|
| Baseline only | +52.76% | +1.47 | -20.11% | +0.28 | 0.321 |
| Baseline + sector graph | +39.88% | +1.25 | -22.09% | -0.95 | 0.159 |
| Sector exposure momentum | +10.34% | +0.57 | -18.18% | -1.07 | 0.000 |

Mean stock-peer edges per graph: 300.0. Average positive ETF exposures per stock: 5.91; negative exposures: 4.79.

## Interpretation guardrails

Sector ETF portfolios overlap their constituents, so ETF edges are a sector context graph, not independent supplier/customer evidence. The historical holdout has been inspected; do not promote a result without a separate prospective comparison.
