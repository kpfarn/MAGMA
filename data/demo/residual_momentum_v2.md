# Sector-residual momentum screen

Protocol `market-sector-residual-momentum-v2`; 140 matched folds (2015-02-02 → 2026-09-11); median universe 99 names.
Betas to SPY plus 9 long-history sector ETFs are fit on the preceding 252 sessions. XLC and XLRE are excluded because their price histories start later. Stock-specific residual returns are accumulated over the next 231 sessions, skipping the most recent 21. The fit and scored windows do not overlap.
Top-20 long-only; costs are 10/25 bps per dollar turnover. Momentum is matched on the same names/dates.

| Split | Folds | Candidate CAGR | Sharpe | Δ vs 6–1/mo (95% CI) | p+ |
|---|---:|---:|---:|---:|---:|
| development | 83 | +15.40% | +0.92 | -0.02% ([-0.57%, +0.48%]) | 0.520 |
| validation | 24 | -2.67% | -0.11 | -0.67% ([-1.79%, +0.49%]) | 0.815 |
| holdout | 33 | +42.10% | +1.57 | +0.85% ([-0.47%, +1.98%]) | 0.101 |
| all | 140 | +17.72% | +0.95 | +0.08% ([-0.44%, +0.59%]) | 0.390 |

## 200-name breadth check

| Split | Folds | Candidate CAGR | Sharpe | Δ vs 6–1/mo (95% CI) | p+ |
|---|---:|---:|---:|---:|---:|
| development | 83 | +13.27% | +0.77 | -0.32% ([-0.90%, +0.25%]) | 0.811 |
| validation | 24 | -5.21% | -0.23 | -0.78% ([-2.08%, +0.68%]) | 0.828 |
| holdout | 33 | +31.76% | +1.22 | +0.20% ([-0.88%, +1.18%]) | 0.393 |
| all | 140 | +13.85% | +0.75 | -0.28% ([-0.82%, +0.25%]) | 0.814 |

## Interpretation limits

This is one fixed hypothesis, not a parameter sweep. Historical dates are contaminated by prior project work; only development/validation can screen it, and any survivor needs a fresh prospective ledger. The factor residual is a proxy, not a canonical industry-neutral factor portfolio.

Generated files: `data/demo/residual_momentum_v2.json`, `data/demo/residual_momentum_v2.md`.
