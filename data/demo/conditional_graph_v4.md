# Conditional predictive graph v4

Protocol `conditional-pca-var-stable-v1`; 128 scored folds (2016-02-02 → 2026-09-11), up to 100 PIT names.

## Fixed architecture

- Remove the top five trailing-window PCA return factors before graph fitting.
- Fit a standardized ridge VAR(3) with alpha 50 in dual/sample space.
- Keep positive source→target coefficients only when their sign is positive in the full window and both contiguous halves; retain at most three links per target.
- Predict returns with the same walk-forward baseline + graph-residual stack and compare it with the exact baseline-only control.
- Same 100-name PIT universe, 126-session graph window, 21-session outcome, top-20 long-only portfolio, and 10/25 bps long turnover costs.

## Paired results

Difference is graph stack minus its matched baseline-only control. p-values are one-sided 12-month moving-block bootstrap tests; the historical holdout has already been inspected and is exploratory.

| Split | Folds | Stable edges/graph | Baseline vs momentum/mo | Graph vs momentum/mo | Graph increment/mo (95% CI; p+) |
|---|---:|---:|---:|---:|---:|
| development | 71 | 300.0 | +0.32% (p 0.046) | +0.32% (p 0.076) | +0.00% ([-0.27%, +0.22%]; p+ 0.525) |
| validation | 24 | 300.0 | -0.35% (p 0.731) | -0.83% (p 0.949) | -0.48% ([-0.65%, -0.32%]; p+ 1.000) |
| holdout | 33 | 300.0 | +1.32% (p 0.001) | +1.20% (p 0.000) | -0.12% ([-0.46%, +0.20%]; p+ 0.757) |
| all | 128 | 300.0 | +0.45% (p 0.029) | +0.33% (p 0.095) | -0.12% ([-0.36%, +0.10%]; p+ 0.853) |

## Portfolio and promotion diagnostics

| Model | Holdout net CAGR | Holdout net Sharpe | Max drawdown | Style alpha t | DSR |
|---|---:|---:|---:|---:|---:|
| Baseline only | +52.76% | +1.47 | -20.11% | +0.28 | 0.319 |
| Baseline + conditional graph | +51.30% | +1.49 | -17.26% | +0.38 | 0.319 |

## Interpretation guardrails

This single fixed-spec experiment is not a blind test: prior graph and return experiments have inspected overlapping dates. Do not promote from the holdout. A positive holdout result must be followed by a separate prospective ledger before claiming that conditional links add value.
