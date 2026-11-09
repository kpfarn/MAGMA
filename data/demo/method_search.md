# Future-link method search

Generated 2026-11-09T16:02:30+00:00; 146 folds (2014-08-01 → 2026-09-11), top 20, 10 bps on long-side turnover.

The search uses development and validation only. The holdout is read once for the selected candidate. Because these folds drove the selection, any holdout pass is exploratory and cannot replace the locked prospective ledger.

## Selected candidate

**blend_fl_expected_0.8** — selected by validation incremental net excess versus momentum.

| Split | Folds | Net CAGR | Net Sharpe | Net excess/mo | p1 | vs momentum/mo | p1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| development | 89 | +18.59% | +1.08 | +0.18% | 0.101 | +0.28% | 0.148 |
| validation | 24 | +8.55% | +0.55 | +0.57% | 0.066 | +0.17% | 0.418 |
| holdout | 33 | +24.87% | +1.47 | +0.17% | 0.341 | -0.76% | 0.801 |

Holdout style-neutral alpha: **-0.16%/mo** (t -0.37, R² 0.27). Deflated Sharpe: **0.040** across 71 logged trials.

**Gate verdict: FAIL** — failed: effect, p_value, deflated_sharpe, factor_alpha

## Top candidates on validation

| Candidate | Dev vs momentum | Val vs momentum |
|---|---:|---:|
| blend_fl_expected_0.8 | +0.28% | +0.17% |
| blend_fl_expected_0.9 | +0.20% | +0.14% |
| future_link_expected | +0.36% | +0.06% |
| blend_fl_expected_0.7 | +0.19% | +0.05% |
| future_link_expected_risk_seeking | +0.50% | +0.01% |
| blend_fl_expected_0.4 | -0.05% | -0.02% |
| blend_fl_expected_0.3 | +0.08% | -0.04% |
| blend_fl_expected_0.5 | -0.03% | -0.04% |
| future_link | +0.26% | -0.05% |
| future_link_momentum_resid | +0.21% | -0.07% |
| future_link_expected_x_momentum | +0.17% | -0.12% |
| regime_exp_l12_s0.3 | +0.05% | -0.13% |
| future_link_expected_resid_plus_momentum | +0.04% | -0.13% |
| future_link_expected_momentum_resid | +0.28% | -0.15% |
| regime_exp_l12_s0.15 | +0.09% | -0.18% |
| blend_fl_expected_0.1 | +0.04% | -0.19% |
| regime_exp_l6_s0.15 | -0.02% | -0.19% |
| regime_exp_l6_s0.3 | -0.04% | -0.19% |
| blend_fl_expected_0.6 | +0.09% | -0.20% |
| blend_fl_expected_0.2 | +0.02% | -0.29% |
| future_link_expected_tilt | +0.02% | -0.30% |
| future_link_expected_risk_averse | +0.20% | -0.31% |
| future_link_expected_plus_resilience | +0.20% | -0.34% |
| regime_fl_l12_s0.15 | +0.05% | -0.40% |
| regime_fl_l6_s0.15 | -0.01% | -0.51% |
| regime_fl_l12_s0.3 | +0.11% | -0.51% |
| regime_fl_l6_s0.3 | +0.04% | -0.72% |

## Limitations

- No sector data, so sector neutrality is not tested.
- The 200-name cohort is not re-scored in this search; a pass here still needs the wide-cohort check.
- Every candidate in the leaderboard is a trial and is counted in the deflated Sharpe.
- The fixed 21-session horizon and top-20 basket are retained; this is a signal/selection search, not a new architecture.
