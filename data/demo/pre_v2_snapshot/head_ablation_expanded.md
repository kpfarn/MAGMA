# Expanded three-head ablation — 2026-10-20

**150 stocks**; 90 monthly out-of-sample folds, 2019-04-04 → 2026-09-11; trailing graph window 126 trading days, 21-day forward return target.

Universe selection: top 150 current S&P 500 constituents by trailing 126-day dollar volume with >= 2200 daily prices. Evaluation cross-sections apply cached point-in-time S&P 500 membership; the eligible cross-section ranged from 148 to 150 names. Scores are percentiles within each date's eligible cross-section. The graph uses the fixed selected cohort.

## Head combinations

| Model | Mean IC (t) | Top−bottom return (t) | LS Sharpe | Top excess | Vol IC | Drawdown IC | Downside spread |
|---|---:|---:|---:|---:|---:|---:|---:|
| Resilience | -0.005 (-0.49) | -0.49% (-1.45) | -0.53 | -0.17% | -0.091 | -0.056 | +0.28% |
| Future link | -0.009 (-1.10) | +0.28% (+0.97) | +0.35 | +0.15% | -0.013 | +0.003 | +0.17% |
| Diffusion | +0.004 (+0.27) | +0.30% (+0.59) | +0.21 | +0.14% | -0.025 | -0.014 | +1.94% |
| Resilience + future link | -0.010 (-1.03) | -0.34% (-1.20) | -0.44 | -0.24% | -0.074 | -0.038 | -0.22% |
| Resilience + diffusion | -0.002 (-0.19) | -0.07% (-0.17) | -0.06 | +0.03% | -0.076 | -0.043 | +2.28% |
| Future link + diffusion | -0.006 (-0.40) | +0.46% (+1.10) | +0.40 | +0.28% | -0.026 | -0.005 | +1.50% |
| Method map (0.5/0.3/0.2) | -0.007 (-0.64) | -0.31% (-0.93) | -0.34 | -0.06% | -0.089 | -0.048 | +0.28% |
| All three, equal | -0.006 (-0.49) | +0.20% (+0.53) | +0.19 | +0.13% | -0.073 | -0.036 | +2.33% |
| Future link + diffusion (50/50) | -0.006 (-0.40) | +0.46% (+1.10) | +0.40 | +0.28% | -0.026 | -0.005 | +1.50% |
| Resilience + diffusion (50/50) | -0.002 (-0.19) | -0.07% (-0.17) | -0.06 | +0.03% | -0.076 | -0.043 | +2.28% |

## Weight sensitivity

The 66-point simplex grid uses 10%-step weights over resilience, future link, and diffusion. This is a descriptive sensitivity scan on the full evaluation sample—not a valid way to select a final recommendation. A weight picked from this table needs a separate untouched holdout or nested walk-forward test.

| Weights (R/F/D) | Mean IC | Top−bottom return | LS Sharpe |
|---|---:|---:|---:|
| 0.0/0.4/0.6 | -0.003 | +0.64% | +0.55 |
| 0.1/0.3/0.6 | -0.003 | +0.51% | +0.41 |
| 0.0/0.5/0.5 | -0.006 | +0.46% | +0.40 |
| 0.2/0.3/0.5 | -0.004 | +0.46% | +0.39 |
| 0.2/0.2/0.6 | -0.001 | +0.49% | +0.38 |
| 0.0/0.3/0.7 | -0.000 | +0.49% | +0.37 |
| 0.0/1.0/0.0 | -0.009 | +0.28% | +0.35 |
| 0.1/0.8/0.1 | -0.009 | +0.31% | +0.34 |

![Head combination metrics](../../.local/heads_ablation_expanded.png)

![Weight sensitivity heatmap](../../.local/heads_ablation_weights.png)

## Interpretation and limitations

- The report includes all three single heads, all three two-head combinations, and three-head blends; the 0.5/0.3/0.2 method-map blend is shown as a comparator, not assumed optimal.
- Monthly folds are non-overlapping at the default 21-day rebalance/horizon. Reported t-statistics are simple fold-level statistics and do not correct for cross-sectional dependence, the weight grid, or other research choices.
- Point-in-time membership restricts evaluation, but the fixed cohort is selected from current constituents by recent liquidity. That survivor/current-liquidity selection can bias results; exits without a priceable forward return are not charged as total losses.
- Long-short results are gross diagnostics without turnover costs, borrow costs, or a portfolio implementation. The three scores are research proxies, not a validated buy list.

Generated outputs: `data/demo/head_ablation_expanded.json`, `data/demo/head_ablation_expanded.md`, `.local/heads_ablation_expanded.png`, `.local/heads_ablation_weights.png`, and `.local/heads_ablation_expanded.csv`.
