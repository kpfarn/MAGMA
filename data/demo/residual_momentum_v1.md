# Sector-residual momentum screen

Protocol `market-sector-residual-momentum-v1`; 75 matched folds (2020-07-06 → 2026-09-11); median universe 99 names.
Betas to SPY plus 11 sector ETFs are fit on the preceding 252 sessions. Stock-specific residual returns are accumulated over the next 231 sessions, skipping the most recent 21. The fit and scored windows do not overlap.
Top-20 long-only; costs are 10/25 bps per dollar turnover. Momentum is matched on the same names/dates.

| Split | Folds | Candidate CAGR | Sharpe | Δ vs 6–1/mo (95% CI) | p+ |
|---|---:|---:|---:|---:|---:|
| development | 18 | +24.70% | +1.69 | -0.18% ([-2.19%, +1.49%]) | 0.566 |
| validation | 24 | -3.05% | -0.10 | -0.67% ([-1.68%, +0.18%]) | 0.803 |
| holdout | 33 | +38.51% | +1.43 | +0.64% ([-0.46%, +1.71%]) | 0.141 |
| all | 75 | +20.51% | +1.00 | +0.03% ([-0.84%, +0.84%]) | 0.476 |

## 200-name breadth check

| Split | Folds | Candidate CAGR | Sharpe | Δ vs 6–1/mo (95% CI) | p+ |
|---|---:|---:|---:|---:|---:|
| development | 18 | +34.44% | +2.48 | +0.47% ([-2.10%, +2.33%]) | 0.357 |
| validation | 24 | -4.03% | -0.12 | -0.64% ([-1.82%, +0.52%]) | 0.808 |
| holdout | 33 | +32.08% | +1.26 | +0.21% ([-0.87%, +1.19%]) | 0.393 |
| all | 75 | +19.76% | +0.98 | -0.00% ([-0.89%, +0.81%]) | 0.501 |

## Interpretation limits

This is one fixed hypothesis, not a parameter sweep. Historical dates are contaminated by prior project work; only development/validation can screen it, and any survivor needs a fresh prospective ledger. The factor residual is a proxy, not a canonical industry-neutral factor portfolio.

Generated files: `data/demo/residual_momentum_v1.json`, `data/demo/residual_momentum_v1.md`.
