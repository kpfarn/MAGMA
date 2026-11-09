# Future-link method search

Generated 2026-11-09T14:26:48+00:00; 146 folds (2014-08-01 → 2026-09-11), top 20, 10 bps on long-side turnover.

The search uses development and validation only. The holdout is read once for the selected candidate. Because these folds drove the selection, any holdout pass is exploratory and cannot replace the locked prospective ledger.

## Selected candidate

**blend_fl_expected_0.8** — selected by validation incremental net excess versus momentum.

| Split | Folds | Net CAGR | Net Sharpe | Net excess/mo | p1 | vs momentum/mo | p1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| development | 89 | +18.70% | +1.05 | +0.19% | 0.073 | +0.29% | 0.148 |
| validation | 24 | +8.44% | +0.53 | +0.57% | 0.065 | +0.17% | 0.410 |
| holdout | 33 | +25.26% | +1.48 | +0.20% | 0.305 | -0.73% | 0.796 |

Holdout style-neutral alpha: **-0.27%/mo** (t -0.69, R² 0.32). Deflated Sharpe: **0.044** across 69 logged trials.

**Gate verdict: FAIL** — failed: effect, p_value, deflated_sharpe, factor_alpha

## Top candidates on validation

| Candidate | Dev vs momentum | Val vs momentum |
|---|---:|---:|
| blend_fl_expected_0.8 | +0.29% | +0.17% |
| blend_fl_expected_0.1 | +0.06% | +0.06% |
| regime_exp_l12_s0.3 | -0.04% | +0.06% |
| future_link_momentum_resid | +0.21% | +0.03% |
| future_link | +0.28% | +0.02% |
| future_link_expected_risk_seeking | +0.57% | -0.01% |
| blend_fl_expected_0.7 | +0.18% | -0.01% |
| future_link_expected_x_momentum | +0.12% | -0.07% |
| regime_exp_l6_s0.3 | -0.05% | -0.08% |
| blend_fl_expected_0.6 | +0.06% | -0.11% |
| blend_fl_expected_0.9 | +0.24% | -0.14% |
| future_link_expected_momentum_resid | +0.25% | -0.16% |
| blend_fl_expected_0.3 | +0.05% | -0.19% |
| blend_fl_expected_0.2 | +0.04% | -0.21% |
| future_link_expected_tilt | +0.04% | -0.21% |
| regime_exp_l6_s0.15 | -0.15% | -0.22% |
| blend_fl_expected_0.4 | -0.03% | -0.23% |
| blend_fl_expected_0.5 | -0.03% | -0.24% |
| regime_exp_l12_s0.15 | -0.08% | -0.25% |
| future_link_expected | +0.43% | -0.25% |
| future_link_expected_resid_plus_momentum | +0.02% | -0.34% |
| future_link_expected_plus_resilience | +0.32% | -0.47% |
| regime_fl_l6_s0.15 | +0.02% | -0.48% |
| future_link_expected_risk_averse | +0.16% | -0.51% |
| regime_fl_l12_s0.15 | +0.02% | -0.51% |
| regime_fl_l12_s0.3 | +0.04% | -0.57% |
| regime_fl_l6_s0.3 | +0.05% | -0.63% |

## Limitations

- No sector data, so sector neutrality is not tested.
- The 200-name cohort is not re-scored in this search; a pass here still needs the wide-cohort check.
- Every candidate in the leaderboard is a trial and is counted in the deflated Sharpe.
- The fixed 21-session horizon and top-20 basket are retained; this is a signal/selection search, not a new architecture.
