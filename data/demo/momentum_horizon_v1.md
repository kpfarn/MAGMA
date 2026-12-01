# Fixed momentum-horizon comparison

Protocol `fixed-cross-sectional-momentum-horizons-v1`; 146 matched monthly folds (2014-08-01 → 2026-09-11); top 20 equal-weight long-only.

Fixed signals: 3–1 (63 sessions, skip 21), 6–1 control (126, skip 21), conventional 12–1 (252, skip 21), and current price relative to its trailing 52-week high. All use the same 252-session-complete names, forward returns, rebalance dates, and costs. No lookback/weight search was run.
Median matched names: 100 (98–100); rebuilt 6–1 score max absolute parity error: 0.00e+00.
Costs: 10 and 25 bps per dollar of long-side turnover; paired six-fold moving-block intervals.

## Net portfolio results

| Split | Folds | Signal | CAGR @10bp | Sharpe @10bp | Max DD @10bp | Excess vs matched universe/mo | Turnover |
|---|---:|---|---:|---:|---:|---:|---:|
| development | 89 | 3–1 momentum | +18.42% | +0.91 | -25.62% | +0.23% | 1.14x |
| development | 89 | 6–1 momentum (control) | +13.93% | +0.76 | -20.43% | -0.12% | 0.76x |
| development | 89 | 12–1 momentum | +13.94% | +0.80 | -22.26% | -0.14% | 0.50x |
| development | 89 | 52-week-high strength | +10.77% | +0.78 | -18.27% | -0.43% | 1.12x |
| validation | 24 | 3–1 momentum | -5.24% | -0.22 | -28.97% | -0.56% | 1.10x |
| validation | 24 | 6–1 momentum (control) | +6.01% | +0.42 | -20.26% | +0.37% | 0.73x |
| validation | 24 | 12–1 momentum | +1.16% | +0.15 | -17.11% | -0.04% | 0.57x |
| validation | 24 | 52-week-high strength | -3.96% | -0.27 | -16.02% | -0.52% | 0.80x |
| holdout | 33 | 3–1 momentum | +33.03% | +1.41 | -17.47% | +0.81% | 1.07x |
| holdout | 33 | 6–1 momentum (control) | +30.19% | +1.12 | -20.26% | +0.73% | 0.67x |
| holdout | 33 | 12–1 momentum | +48.55% | +1.46 | -18.92% | +1.93% | 0.47x |
| holdout | 33 | 52-week-high strength | +22.53% | +1.19 | -14.33% | +0.05% | 1.14x |
| all | 146 | 3–1 momentum | +17.20% | +0.87 | -34.28% | +0.23% | 1.12x |
| all | 146 | 6–1 momentum (control) | +16.03% | +0.81 | -26.74% | +0.15% | 0.74x |
| all | 146 | 12–1 momentum | +18.65% | +0.90 | -22.26% | +0.35% | 0.50x |
| all | 146 | 52-week-high strength | +10.70% | +0.74 | -18.27% | -0.33% | 1.07x |

## Paired return difference vs the 6–1 control

Positive differences favor the alternative horizon. These are nominal retrospective intervals; all historical outcomes have been inspected in prior work.

| Split | Candidate | Cost | Mean difference/mo | 95% CI | One-sided p |
|---|---|---:|---:|---:|---:|
| development | 3–1 momentum | 10 bps | +0.35% | [-0.16%, +0.82%] | 0.078 |
| development | 3–1 momentum | 25 bps | +0.29% | [-0.20%, +0.76%] | 0.118 |
| development | 12–1 momentum | 10 bps | -0.01% | [-0.67%, +0.53%] | 0.519 |
| development | 12–1 momentum | 25 bps | +0.02% | [-0.67%, +0.55%] | 0.468 |
| development | 52-week-high strength | 10 bps | -0.30% | [-1.00%, +0.35%] | 0.823 |
| development | 52-week-high strength | 25 bps | -0.36% | [-1.11%, +0.31%] | 0.861 |
| validation | 3–1 momentum | 10 bps | -0.93% | [-1.40%, -0.34%] | 0.959 |
| validation | 3–1 momentum | 25 bps | -0.98% | [-1.48%, -0.42%] | 0.966 |
| validation | 12–1 momentum | 10 bps | -0.41% | [-1.80%, +0.78%] | 0.734 |
| validation | 12–1 momentum | 25 bps | -0.38% | [-1.80%, +0.75%] | 0.721 |
| validation | 52-week-high strength | 10 bps | -0.88% | [-2.12%, +0.65%] | 0.904 |
| validation | 52-week-high strength | 25 bps | -0.89% | [-2.03%, +0.65%] | 0.907 |
| holdout | 3–1 momentum | 10 bps | +0.08% | [-0.58%, +0.79%] | 0.451 |
| holdout | 3–1 momentum | 25 bps | +0.01% | [-0.63%, +0.70%] | 0.490 |
| holdout | 12–1 momentum | 10 bps | +1.20% | [+0.25%, +1.99%] | 0.015 |
| holdout | 12–1 momentum | 25 bps | +1.23% | [+0.26%, +2.04%] | 0.013 |
| holdout | 52-week-high strength | 10 bps | -0.69% | [-1.67%, +0.36%] | 0.789 |
| holdout | 52-week-high strength | 25 bps | -0.76% | [-1.76%, +0.29%] | 0.812 |
| all | 3–1 momentum | 10 bps | +0.08% | [-0.31%, +0.47%] | 0.362 |
| all | 3–1 momentum | 25 bps | +0.02% | [-0.37%, +0.41%] | 0.463 |
| all | 12–1 momentum | 10 bps | +0.20% | [-0.32%, +0.71%] | 0.216 |
| all | 12–1 momentum | 25 bps | +0.23% | [-0.34%, +0.74%] | 0.176 |
| all | 52-week-high strength | 10 bps | -0.49% | [-1.04%, +0.05%] | 0.949 |
| all | 52-week-high strength | 25 bps | -0.54% | [-1.10%, +0.00%] | 0.965 |

## 200-name breadth check

Same fixed signals on 146 200-name PIT folds; median complete-history coverage 199 names. No model was refit.

| Split | Signal | CAGR @10bp | Sharpe | Max DD | Difference vs 6–1/mo (95% CI) |
|---|---|---:|---:|---:|---:|
| development | 3–1 momentum | +16.97% | +0.82 | -26.17% | +0.06% ([-0.54%, +0.61%]) |
| development | 6–1 momentum (control) | +16.62% | +0.85 | -21.63% | control |
| development | 12–1 momentum | +11.39% | +0.65 | -26.20% | -0.40% ([-1.12%, +0.22%]) |
| development | 52-week-high strength | +11.07% | +0.81 | -20.08% | -0.50% ([-1.26%, +0.23%]) |
| validation | 3–1 momentum | -9.34% | -0.40 | -27.72% | -1.08% ([-1.63%, -0.51%]) |
| validation | 6–1 momentum (control) | +2.51% | +0.23 | -26.00% | control |
| validation | 12–1 momentum | +2.69% | +0.23 | -17.80% | -0.02% ([-1.84%, +1.69%]) |
| validation | 52-week-high strength | -6.40% | -0.28 | -26.38% | -0.84% ([-2.38%, +1.02%]) |
| holdout | 3–1 momentum | +23.68% | +1.04 | -17.40% | -0.60% ([-1.72%, +0.52%]) |
| holdout | 6–1 momentum (control) | +30.52% | +1.07 | -23.60% | control |
| holdout | 12–1 momentum | +46.02% | +1.37 | -20.36% | +1.00% ([-0.25%, +1.96%]) |
| holdout | 52-week-high strength | +15.69% | +0.89 | -13.39% | -1.25% ([-2.91%, +0.34%]) |
| all | 3–1 momentum | +13.58% | +0.69 | -35.62% | -0.28% ([-0.77%, +0.18%]) |
| all | 6–1 momentum (control) | +17.12% | +0.81 | -33.70% | control |
| all | 12–1 momentum | +16.85% | +0.79 | -26.20% | -0.02% ([-0.63%, +0.58%]) |
| all | 52-week-high strength | +8.97% | +0.62 | -26.38% | -0.73% ([-1.42%, -0.04%]) |

## Readout limits and next step

The development/validation rows are the relevant retrospective screen; the 2024–2026 holdout is already contaminated by earlier project experiments. The 12–1 and 52-week-high signals are fixed literature-based pivots; 3–1 is a reference, not a parameter sweep. None is a new blind test. Any promising candidate must be frozen in a separate prospective ledger and compared against the existing 6–1 baseline without overlapping 21-session outcomes.

This test uses observed adjusted-price returns and selected 100/200-name PIT cohorts. It does not establish capacity or account for market impact, tax, or delisting outcomes beyond the supplied fold labels.

Generated files: `data/demo/momentum_horizon_v1.json`, `data/demo/momentum_horizon_v1.md`.
