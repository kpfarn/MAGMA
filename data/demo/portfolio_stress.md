# Matched point-in-time portfolio stress diagnostics

Protocol `matched-pit-left-tail-diagnostics-v1`; 128 matched monthly folds (2016-02-02 → 2026-09-11).

Evaluation only: no signals were refit, no graph architecture changed, and no weights were selected.
All strategies are compared on the exact intersection of SEC-quality, three-head, and regime-switch report dates.
Costs are taken from each frozen report (10/25 bps per dollar of long turnover); stress-period rows use 10 bps.

## Matched 10 bps results

| Split | Model | CAGR | Sharpe | Max DD | ES 10% | Worst fold |
|---|---|---:|---:|---:|---:|---:|
| development | Momentum | +17.92% | +0.90 | -20.43% | -9.22% | -15.54% |
| development | Future-link expected PR | +27.83% | +1.37 | -22.30% | -7.25% | -16.99% |
| development | Low volatility | +16.41% | +1.15 | -18.21% | -6.47% | -13.19% |
| development | Low downside frequency | +18.18% | +1.08 | -18.38% | -7.60% | -13.95% |
| development | Resilience | +18.23% | +1.07 | -24.23% | -7.93% | -17.28% |
| development | SEC quality | +22.15% | +1.06 | -23.67% | -9.24% | -18.53% |
| development | Quality + momentum | +20.46% | +1.02 | -22.22% | -8.98% | -16.00% |
| validation | Momentum | +6.01% | +0.42 | -20.26% | -8.20% | -9.80% |
| validation | Future-link expected PR | +2.28% | +0.21 | -18.96% | -6.47% | -6.80% |
| validation | Low volatility | +0.11% | +0.06 | -10.46% | -4.45% | -5.61% |
| validation | Low downside frequency | -2.09% | -0.09 | -14.96% | -6.92% | -7.93% |
| validation | Resilience | +3.04% | +0.27 | -15.56% | -5.79% | -6.69% |
| validation | SEC quality | -4.53% | -0.05 | -33.63% | -10.44% | -12.05% |
| validation | Quality + momentum | +2.21% | +0.21 | -27.25% | -9.77% | -10.28% |
| holdout | Momentum | +32.74% | +1.19 | -20.52% | -11.41% | -20.52% |
| holdout | Future-link expected PR | +21.88% | +1.38 | -12.08% | -5.98% | -8.03% |
| holdout | Low volatility | +10.17% | +1.18 | -4.16% | -2.83% | -4.10% |
| holdout | Low downside frequency | +36.93% | +1.88 | -11.07% | -6.59% | -10.85% |
| holdout | Resilience | +16.14% | +1.37 | -9.22% | -4.26% | -5.09% |
| holdout | SEC quality | +29.35% | +1.55 | -13.44% | -6.77% | -13.44% |
| holdout | Quality + momentum | +32.96% | +1.23 | -18.01% | -11.01% | -18.01% |
| all | Momentum | +19.17% | +0.91 | -26.74% | -10.57% | -20.52% |
| all | Future-link expected PR | +21.10% | +1.13 | -22.30% | -7.58% | -16.99% |
| all | Low volatility | +11.57% | +0.95 | -18.21% | -5.59% | -13.19% |
| all | Low downside frequency | +18.49% | +1.10 | -18.38% | -7.82% | -13.95% |
| all | Resilience | +14.69% | +0.96 | -24.23% | -6.98% | -17.28% |
| all | SEC quality | +18.37% | +0.90 | -33.63% | -10.17% | -18.53% |
| all | Quality + momentum | +19.82% | +0.93 | -28.24% | -10.70% | -18.01% |

## Full-period paired differences vs momentum

Positive mean difference favors candidate returns; positive ES difference means a less-negative lower 10% tail.
Intervals are paired six-fold moving-block bootstrap 95% CIs for descriptive risk summaries; these historical comparisons were not preregistered.

| Model | Cost | Mean return difference (CI) | ES 10% difference (CI) |
|---|---:|---:|---:|
| Future-link expected PR | 10 bps | +0.07% ([-0.75%, +0.77%]) | +3.00% ([+0.39%, +6.11%]) |
| Future-link expected PR | 25 bps | +0.07% ([-0.70%, +0.78%]) | +3.00% ([+0.49%, +6.24%]) |
| Low volatility | 10 bps | -0.69% ([-1.63%, +0.18%]) | +4.99% ([+2.04%, +8.11%]) |
| Low volatility | 25 bps | -0.62% ([-1.51%, +0.23%]) | +5.07% ([+2.11%, +8.41%]) |
| Low downside frequency | 10 bps | -0.13% ([-0.75%, +0.40%]) | +2.75% ([+0.94%, +5.04%]) |
| Low downside frequency | 25 bps | -0.12% ([-0.70%, +0.45%]) | +2.79% ([+0.96%, +5.15%]) |
| Resilience | 10 bps | -0.42% ([-1.22%, +0.28%]) | +3.59% ([+0.53%, +6.94%]) |
| Resilience | 25 bps | -0.49% ([-1.26%, +0.22%]) | +3.55% ([+0.65%, +6.92%]) |
| SEC quality | 10 bps | -0.07% ([-0.68%, +0.54%]) | +0.40% ([-1.65%, +3.21%]) |
| SEC quality | 25 bps | +0.02% ([-0.60%, +0.60%]) | +0.51% ([-1.56%, +3.23%]) |
| Quality + momentum | 10 bps | +0.05% ([-0.23%, +0.34%]) | -0.13% ([-0.97%, +0.72%]) |
| Quality + momentum | 25 bps | +0.07% ([-0.21%, +0.38%]) | -0.10% ([-0.90%, +0.76%]) |

## Stress cohorts

### Spy Risk Off

| Split | Folds | Model | Mean return | ES 10% |
|---|---:|---|---:|---:|
| development | 7 | Momentum | +3.54% | -15.54% |
| development | 7 | Future-link expected PR | +6.48% | -16.99% |
| development | 7 | Low volatility | +3.05% | -13.19% |
| development | 7 | Low downside frequency | +3.54% | -13.95% |
| development | 7 | Resilience | +4.05% | -17.28% |
| development | 7 | SEC quality | +5.59% | -18.53% |
| development | 7 | Quality + momentum | +4.02% | -16.00% |
| validation | 9 | Momentum | +1.37% | -9.27% |
| validation | 9 | Future-link expected PR | +2.25% | -6.80% |
| validation | 9 | Low volatility | +0.15% | -3.95% |
| validation | 9 | Low downside frequency | +0.44% | -7.93% |
| validation | 9 | Resilience | +1.02% | -6.69% |
| validation | 9 | SEC quality | +1.85% | -12.05% |
| validation | 9 | Quality + momentum | +1.88% | -9.69% |
| holdout | 3 | Momentum | +5.45% | +2.31% |
| holdout | 3 | Future-link expected PR | +4.29% | -1.11% |
| holdout | 3 | Low volatility | +0.36% | -2.95% |
| holdout | 3 | Low downside frequency | +4.14% | -0.24% |
| holdout | 3 | Resilience | +0.98% | -3.04% |
| holdout | 3 | SEC quality | +3.24% | -3.62% |
| holdout | 3 | Quality + momentum | +6.19% | +2.62% |
| all | 19 | Momentum | +2.81% | -12.40% |
| all | 19 | Future-link expected PR | +4.13% | -11.90% |
| all | 19 | Low volatility | +1.25% | -8.57% |
| all | 19 | Low downside frequency | +2.17% | -10.94% |
| all | 19 | Resilience | +2.13% | -11.98% |
| all | 19 | SEC quality | +3.45% | -15.29% |
| all | 19 | Quality + momentum | +3.35% | -12.85% |

### Negative Universe

| Split | Folds | Model | Mean return | ES 10% |
|---|---:|---|---:|---:|
| development | 20 | Momentum | -4.78% | -13.77% |
| development | 20 | Future-link expected PR | -3.55% | -13.62% |
| development | 20 | Low volatility | -2.92% | -12.01% |
| development | 20 | Low downside frequency | -3.80% | -11.97% |
| development | 20 | Resilience | -3.80% | -13.93% |
| development | 20 | SEC quality | -4.24% | -15.37% |
| development | 20 | Quality + momentum | -4.53% | -14.30% |
| validation | 12 | Momentum | -2.90% | -9.54% |
| validation | 12 | Future-link expected PR | -4.35% | -6.63% |
| validation | 12 | Low volatility | -1.91% | -4.70% |
| validation | 12 | Low downside frequency | -2.64% | -7.28% |
| validation | 12 | Resilience | -3.57% | -6.34% |
| validation | 12 | SEC quality | -6.12% | -11.12% |
| validation | 12 | Quality + momentum | -4.27% | -9.99% |
| holdout | 10 | Momentum | -3.99% | -20.52% |
| holdout | 10 | Future-link expected PR | -3.34% | -8.03% |
| holdout | 10 | Low volatility | -0.21% | -4.10% |
| holdout | 10 | Low downside frequency | -2.11% | -10.85% |
| holdout | 10 | Resilience | -2.66% | -5.09% |
| holdout | 10 | SEC quality | -2.99% | -13.44% |
| holdout | 10 | Quality + momentum | -3.49% | -18.01% |
| all | 42 | Momentum | -4.06% | -15.70% |
| all | 42 | Future-link expected PR | -3.73% | -10.00% |
| all | 42 | Low volatility | -1.98% | -8.25% |
| all | 42 | Low downside frequency | -3.07% | -10.43% |
| all | 42 | Resilience | -3.46% | -10.26% |
| all | 42 | SEC quality | -4.48% | -13.55% |
| all | 42 | Quality + momentum | -4.21% | -15.11% |

### Universe Below Minus 3Pct

| Split | Folds | Model | Mean return | ES 10% |
|---|---:|---|---:|---:|
| development | 9 | Momentum | -8.36% | -15.54% |
| development | 9 | Future-link expected PR | -6.36% | -16.99% |
| development | 9 | Low volatility | -5.71% | -13.19% |
| development | 9 | Low downside frequency | -6.82% | -13.95% |
| development | 9 | Resilience | -7.03% | -17.28% |
| development | 9 | SEC quality | -8.14% | -18.53% |
| development | 9 | Quality + momentum | -8.09% | -16.00% |
| validation | 10 | Momentum | -3.62% | -9.80% |
| validation | 10 | Future-link expected PR | -4.90% | -6.80% |
| validation | 10 | Low volatility | -2.17% | -5.61% |
| validation | 10 | Low downside frequency | -3.51% | -7.93% |
| validation | 10 | Resilience | -3.97% | -6.69% |
| validation | 10 | SEC quality | -7.27% | -12.05% |
| validation | 10 | Quality + momentum | -5.37% | -10.28% |
| holdout | 3 | Momentum | -14.24% | -20.52% |
| holdout | 3 | Future-link expected PR | -5.27% | -7.75% |
| holdout | 3 | Low volatility | -0.26% | -2.30% |
| holdout | 3 | Low downside frequency | -7.55% | -10.85% |
| holdout | 3 | Resilience | -4.12% | -5.09% |
| holdout | 3 | SEC quality | -7.82% | -13.44% |
| holdout | 3 | Quality + momentum | -12.66% | -18.01% |
| all | 22 | Momentum | -7.01% | -18.21% |
| all | 22 | Future-link expected PR | -5.55% | -11.66% |
| all | 22 | Low volatility | -3.36% | -9.96% |
| all | 22 | Low downside frequency | -5.41% | -11.60% |
| all | 22 | Resilience | -5.24% | -12.07% |
| all | 22 | SEC quality | -7.70% | -14.73% |
| all | 22 | Quality + momentum | -7.48% | -17.07% |

## Universe and turnover-buffer robustness

Same four frozen rankings, evaluated on each report's own point-in-time eligible cohort. The main comparison is 10 bps; 25 bps is cost sensitivity. Paired bootstrap intervals compare each candidate with momentum within the same dates and cohort.

| Cohort | Split | Folds | Model | CAGR | Sharpe | Max DD | ES 10% |
|---|---|---:|---|---:|---:|---:|---:|
| 100 names | development | 89 | Momentum | +14.19% | +0.78 | -20.48% | -9.25% |
| 100 names | development | 89 | Future-link expected PR | +21.94% | +1.16 | -22.30% | -7.74% |
| 100 names | development | 89 | Low volatility | +14.17% | +1.05 | -18.21% | -6.68% |
| 100 names | development | 89 | Low downside frequency | +14.56% | +0.90 | -18.38% | -8.33% |
| 100 names | validation | 24 | Momentum | +5.55% | +0.40 | -20.26% | -8.19% |
| 100 names | validation | 24 | Future-link expected PR | +2.28% | +0.21 | -18.96% | -6.47% |
| 100 names | validation | 24 | Low volatility | -0.16% | +0.04 | -10.46% | -4.45% |
| 100 names | validation | 24 | Low downside frequency | -2.78% | -0.15 | -15.28% | -7.04% |
| 100 names | holdout | 33 | Momentum | +27.91% | +1.18 | -19.45% | -10.94% |
| 100 names | holdout | 33 | Future-link expected PR | +21.88% | +1.38 | -12.08% | -5.98% |
| 100 names | holdout | 33 | Low volatility | +10.53% | +1.19 | -4.57% | -2.87% |
| 100 names | holdout | 33 | Low downside frequency | +30.48% | +1.73 | -11.26% | -6.76% |
| 100 names | all | 146 | Momentum | +15.65% | +0.83 | -24.06% | -9.88% |
| 100 names | all | 146 | Future-link expected PR | +18.45% | +1.03 | -22.30% | -7.58% |
| 100 names | all | 146 | Low volatility | +10.87% | +0.90 | -18.21% | -5.67% |
| 100 names | all | 146 | Low downside frequency | +14.84% | +0.94 | -18.38% | -8.04% |
| 100 names, buffer 10 | development | 89 | Momentum | +15.20% | +0.83 | -20.76% | -9.27% |
| 100 names, buffer 10 | development | 89 | Future-link expected PR | +21.29% | +1.13 | -22.61% | -8.02% |
| 100 names, buffer 10 | development | 89 | Low volatility | +13.71% | +1.05 | -17.14% | -6.46% |
| 100 names, buffer 10 | development | 89 | Low downside frequency | +15.23% | +0.93 | -18.69% | -8.41% |
| 100 names, buffer 10 | validation | 24 | Momentum | +2.87% | +0.24 | -26.80% | -9.56% |
| 100 names, buffer 10 | validation | 24 | Future-link expected PR | +1.10% | +0.15 | -16.57% | -6.31% |
| 100 names, buffer 10 | validation | 24 | Low volatility | +0.38% | +0.09 | -11.08% | -3.62% |
| 100 names, buffer 10 | validation | 24 | Low downside frequency | -0.80% | +0.01 | -15.85% | -6.78% |
| 100 names, buffer 10 | holdout | 33 | Momentum | +30.73% | +1.20 | -19.16% | -11.38% |
| 100 names, buffer 10 | holdout | 33 | Future-link expected PR | +21.53% | +1.42 | -10.57% | -5.72% |
| 100 names, buffer 10 | holdout | 33 | Low volatility | +13.02% | +1.34 | -4.74% | -3.03% |
| 100 names, buffer 10 | holdout | 33 | Low downside frequency | +32.39% | +1.87 | -9.55% | -6.10% |
| 100 names, buffer 10 | all | 146 | Momentum | +16.36% | +0.84 | -31.02% | -10.25% |
| 100 names, buffer 10 | all | 146 | Future-link expected PR | +17.77% | +1.02 | -22.61% | -7.47% |
| 100 names, buffer 10 | all | 146 | Low volatility | +11.25% | +0.94 | -17.14% | -5.34% |
| 100 names, buffer 10 | all | 146 | Low downside frequency | +16.01% | +1.00 | -18.69% | -7.88% |
| 200 names | development | 89 | Momentum | +17.99% | +0.93 | -21.95% | -9.11% |
| 200 names | development | 89 | Future-link expected PR | +15.54% | +0.87 | -26.24% | -8.73% |
| 200 names | development | 89 | Low volatility | +12.33% | +0.98 | -17.35% | -6.19% |
| 200 names | development | 89 | Low downside frequency | +15.88% | +0.96 | -19.06% | -8.17% |
| 200 names | validation | 24 | Momentum | +1.99% | +0.20 | -25.12% | -11.87% |
| 200 names | validation | 24 | Future-link expected PR | +2.02% | +0.19 | -20.16% | -7.88% |
| 200 names | validation | 24 | Low volatility | +2.15% | +0.25 | -8.01% | -3.79% |
| 200 names | validation | 24 | Low downside frequency | -0.07% | +0.06 | -13.36% | -7.60% |
| 200 names | holdout | 33 | Momentum | +27.58% | +1.08 | -28.98% | -12.24% |
| 200 names | holdout | 33 | Future-link expected PR | +16.68% | +1.13 | -12.52% | -6.66% |
| 200 names | holdout | 33 | Low volatility | +8.27% | +1.01 | -5.30% | -2.75% |
| 200 names | holdout | 33 | Low downside frequency | +22.84% | +1.51 | -12.22% | -6.49% |
| 200 names | all | 146 | Momentum | +17.25% | +0.84 | -31.54% | -10.94% |
| 200 names | all | 146 | Future-link expected PR | +13.45% | +0.80 | -26.24% | -8.33% |
| 200 names | all | 146 | Low volatility | +9.67% | +0.86 | -17.35% | -5.15% |
| 200 names | all | 146 | Low downside frequency | +14.60% | +0.94 | -19.06% | -7.94% |

### All-period tail improvement vs momentum

| Cohort | Candidate | Cost | Mean return difference (95% CI) | ES 10% improvement (95% CI) |
|---|---|---:|---:|
| 100 names | Future-link expected PR | 10 bps | +0.17% ([-0.44%, +0.73%]) | +2.30% ([+0.37%, +4.73%]) |
| 100 names | Future-link expected PR | 25 bps | +0.15% ([-0.49%, +0.74%]) | +2.29% ([+0.36%, +4.79%]) |
| 100 names | Low volatility | 10 bps | -0.46% ([-1.21%, +0.27%]) | +4.21% ([+2.02%, +6.66%]) |
| 100 names | Low volatility | 25 bps | -0.39% ([-1.16%, +0.31%]) | +4.29% ([+2.05%, +6.73%]) |
| 100 names | Low downside frequency | 10 bps | -0.12% ([-0.61%, +0.34%]) | +1.84% ([+0.36%, +3.73%]) |
| 100 names | Low downside frequency | 25 bps | -0.11% ([-0.62%, +0.34%]) | +1.87% ([+0.47%, +3.78%]) |
| 100 names, buffer 10 | Future-link expected PR | 10 bps | +0.05% ([-0.59%, +0.65%]) | +2.78% ([+0.79%, +4.96%]) |
| 100 names, buffer 10 | Future-link expected PR | 25 bps | +0.04% ([-0.59%, +0.63%]) | +2.79% ([+0.79%, +4.95%]) |
| 100 names, buffer 10 | Low volatility | 10 bps | -0.50% ([-1.31%, +0.27%]) | +4.92% ([+2.65%, +7.26%]) |
| 100 names, buffer 10 | Low volatility | 25 bps | -0.44% ([-1.25%, +0.30%]) | +4.99% ([+2.66%, +7.37%]) |
| 100 names, buffer 10 | Low downside frequency | 10 bps | -0.10% ([-0.59%, +0.37%]) | +2.38% ([+0.68%, +4.35%]) |
| 100 names, buffer 10 | Low downside frequency | 25 bps | -0.08% ([-0.56%, +0.39%]) | +2.40% ([+0.67%, +4.40%]) |
| 200 names | Future-link expected PR | 10 bps | -0.35% ([-0.95%, +0.20%]) | +2.61% ([+0.08%, +5.55%]) |
| 200 names | Future-link expected PR | 25 bps | -0.35% ([-0.95%, +0.21%]) | +2.62% ([+0.14%, +5.51%]) |
| 200 names | Low volatility | 10 bps | -0.71% ([-1.63%, +0.16%]) | +5.79% ([+2.93%, +9.09%]) |
| 200 names | Low volatility | 25 bps | -0.63% ([-1.53%, +0.21%]) | +5.87% ([+3.11%, +9.22%]) |
| 200 names | Low downside frequency | 10 bps | -0.29% ([-0.87%, +0.27%]) | +3.00% ([+1.08%, +5.41%]) |
| 200 names | Low downside frequency | 25 bps | -0.27% ([-0.87%, +0.27%]) | +3.03% ([+1.10%, +5.44%]) |

## Interpretation limits

These are retrospective diagnostics on previously inspected calendar dates, not a new holdout. Tail estimates are noisy, especially in the 2022–2023 validation window and conditional stress subsets. A lower expected shortfall or drawdown is not evidence of positive alpha; do not use this report to select a new blend. The prospective locked tests remain the route to confirmation.
The existing locked prospective ledger currently has 0 settled and 1 pending signals out of 1; its protocol requires 60 non-overlapping signals before inference. The low-downside and momentum comparators are already included there, so do not alter that frozen protocol.

Generated files: `data/demo/portfolio_stress.json`, `data/demo/portfolio_stress.md`.
