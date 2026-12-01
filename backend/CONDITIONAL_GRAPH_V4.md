# Conditional predictive graph v4

**Run:** `make conditional-graph-v4`  
**Report:** `data/demo/conditional_graph_v4.md`  
**Protocol:** `conditional-pca-var-stable-v1`

This experiment replaces pairwise lead-lag correlation with a factor-residualized
multivariate VAR(3). It removes the five leading return PCs in each trailing
window, fits standardized ridge coefficients (`alpha=50`), and retains positive
source-to-target links whose sign agrees in the full window and both contiguous
halves. It keeps at most three links per target. Features feed the same
walk-forward baseline-plus-residual model and are evaluated against its exact
baseline-only control.

## Result

Across 128 folds, the graph did not add measurable long-only return value over
the matched baseline. Its incremental return was `0.00%/month` in development,
`-0.48%` in validation, `-0.12%` in holdout (95% CI `-0.46%` to `+0.20%`,
one-sided p for a positive increment `0.757`), and `-0.12%` over all folds.
Holdout baseline and graph versions both beat momentum, but the baseline-only
version was ahead by `0.12%/month`.

The graph's holdout portfolio had a slightly smaller max drawdown (`-17.26%`
versus `-20.11%`) and similar Sharpe (`1.49` versus `1.47`), but those are
descriptive risk differences on an inspected holdout, not a validated risk
benefit. No separate v4 prospective ledger was started because the graph failed
to show a positive incremental return contribution.

The edge count was exactly 300 per graph (three per target) in every split. Thus
the stability rule checked coefficient signs but did not produce a variable or
confidence-calibrated graph density; the experiment tests this fixed top-three
construction. PCA factors are latent return factors, not point-in-time sector
labels. The holdout is already inspected, so the report is exploratory and not a
promotion result.
