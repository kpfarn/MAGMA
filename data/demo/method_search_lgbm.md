# Future-link method search

Generated 2026-11-09T16:24:58+00:00; 146 folds (2014-08-01 → 2026-09-11), top 20, 10 bps on long-side turnover.

The search uses development and validation only. The holdout is read once for the selected candidate. Because these folds drove the selection, any holdout pass is exploratory and cannot replace the locked prospective ledger.

## Selected candidate

**future_link_expected_risk_seeking** — selected by validation incremental net excess versus momentum.

| Split | Folds | Net CAGR | Net Sharpe | Net excess/mo | p1 | vs momentum/mo | p1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| development | 89 | +22.56% | +1.23 | +0.47% | 0.002 | +0.56% | 0.049 |
| validation | 24 | +11.74% | +0.66 | +0.84% | 0.005 | +0.44% | 0.300 |
| holdout | 33 | +21.36% | +1.32 | -0.08% | 0.567 | -1.00% | 0.864 |

Holdout style-neutral alpha: **-0.22%/mo** (t -0.46, R² 0.29). Deflated Sharpe: **0.007** across 98 logged trials.

**Gate verdict: FAIL** — failed: effect, p_value, deflated_sharpe, factor_alpha

## Top candidates on validation

| Candidate | Dev vs momentum | Val vs momentum |
|---|---:|---:|
| future_link_expected_risk_seeking | +0.56% | +0.44% |
| future_link_expected | +0.37% | +0.31% |
| future_link_expected_plus_resilience | +0.37% | +0.29% |
| blend_fl_expected_0.9 | +0.34% | +0.29% |
| future_link_expected_momentum_resid | +0.29% | +0.16% |
| blend_fl_expected_0.8 | +0.28% | +0.16% |
| future_link_momentum_resid | +0.08% | +0.10% |
| blend_fl_expected_0.3 | +0.12% | +0.09% |
| future_link_expected_risk_averse | +0.08% | +0.07% |
| future_link | +0.24% | +0.03% |
| blend_fl_expected_0.4 | +0.05% | +0.02% |
| blend_fl_expected_0.7 | +0.14% | -0.03% |
| future_link_expected_resid_plus_momentum | +0.14% | -0.05% |
| regime_fl_l12_s0.3 | +0.08% | -0.06% |
| regime_exp_l12_s0.15 | +0.18% | -0.09% |
| blend_fl_expected_0.5 | +0.05% | -0.10% |
| blend_fl_expected_0.1 | +0.00% | -0.11% |
| blend_fl_expected_0.2 | +0.12% | -0.14% |
| future_link_expected_tilt | +0.11% | -0.14% |
| regime_fl_l6_s0.3 | +0.07% | -0.15% |
| regime_exp_l12_s0.3 | +0.05% | -0.15% |
| regime_fl_l12_s0.15 | +0.05% | -0.16% |
| regime_exp_l6_s0.15 | +0.04% | -0.21% |
| regime_exp_l6_s0.3 | +0.12% | -0.22% |
| future_link_expected_x_momentum | +0.11% | -0.25% |
| blend_fl_expected_0.6 | +0.08% | -0.40% |
| regime_fl_l6_s0.15 | +0.13% | -0.47% |

## Limitations

- No sector data, so sector neutrality is not tested.
- The 200-name cohort is not re-scored in this search; a pass here still needs the wide-cohort check.
- Every candidate in the leaderboard is a trial and is counted in the deflated Sharpe.
- The fixed 21-session horizon and top-20 basket are retained; this is a signal/selection search, not a new architecture.
