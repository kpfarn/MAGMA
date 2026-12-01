# Future-link v3 — baseline + graph residual stack

Generated 2026-11-09T23:12:45+00:00; 128 folds (2016-02-02 → 2026-09-11), up to 100 names, top 20, 10 bps long-side cost.

## What this version uses

- **Edge target:** next-month lead-lag correlation weight (continuous), not a binary edge.
- **Edge models:** separate retention and formation regressors. Ridge is the primary model; LightGBM is a secondary nonlinear check. Training is walk-forward on completed transitions.
- **Weighted forecast graph:** predicted retention + formation weights. Scores use PageRank of the weighted graph, a top-3 sparsified variant, and the weighted Δ PageRank.
- **Direct return bridge:** walk-forward cross-sectional ridge/LightGBM on graph-derived node features: expected PageRank, centrality change, expected in/out degree, current degree, weight to top-10 leaders, neighbour momentum/risk, momentum, low-vol, low-downside, and resilience.
- **Residual-stack architecture (v3):** a separate ridge model predicts only the return residual after a fold-wise momentum/low-risk baseline fit; the historical baseline forecast is added back at scoring time. A baseline-only control uses the identical baseline fit and omits the graph residual.
- **Unchanged:** point-in-time universe, 126-session graph, 21-session horizon, top-20 equal-weight long-only, 10/25 bps costs.

**Not used in this pass:** sector/supply-chain/news graphs, GNNs, a new universe or horizon, long-short/sector-neutral portfolios, or borrow/impact costs.

## Gate results

Promotion requires holdout incremental net excess vs momentum ≥ +0.30%/mo, one-sided p < 0.05, deflated Sharpe ≥ 0.95, style-neutral alpha t ≥ 1.645, and positive development/validation.

| Candidate | Dev vs momentum | Val vs momentum | Holdout vs momentum | p1 | Alpha t | DSR | Verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| Edge weight ridge → PageRank | +0.37% | -0.08% | -0.93% | 0.814 | -0.24 | 0.006 | **fail** |
| Edge weight ridge → PageRank (top-3) | +0.20% | -0.28% | -0.83% | 0.823 | -0.27 | 0.014 | **fail** |
| Edge weight LightGBM → PageRank | +0.33% | -0.33% | -0.85% | 0.799 | -0.32 | 0.010 | **fail** |
| Edge weight ridge Δ PageRank | -0.23% | -0.76% | -1.66% | 0.981 | -0.01 | 0.000 | **fail** |
| Direct return ridge | +0.28% | -0.66% | +0.45% | 0.047 | -0.79 | 0.136 | **fail** |
| Direct return ridge (rolling 48) | +0.32% | -0.11% | -0.02% | 0.519 | -0.45 | 0.059 | **fail** |
| Direct return ridge (rank target) | +0.14% | -0.30% | -0.16% | 0.639 | -0.60 | 0.081 | **fail** |
| Direct return ridge (rolling, rank) | +0.09% | -0.53% | -0.28% | 0.632 | -0.04 | 0.047 | **fail** |
| Direct return LightGBM | +0.03% | -0.63% | +0.23% | 0.333 | -0.33 | 0.101 | **fail** |
| Direct return LightGBM (rolling 48) | +0.30% | -1.57% | +0.19% | 0.425 | +0.89 | 0.201 | **fail** |
| Baseline + graph residual stack | +0.33% | -0.13% | +0.63% | 0.005 | -0.11 | 0.221 | **fail** |

## Matched baseline-only ablation

Paired difference is baseline + graph minus the baseline-only control, using the same dates, top-20 long-only construction, and 10 bps long-side cost. The p-value is a one-sided 12-month moving-block bootstrap.

| Split | Folds | Baseline-only vs momentum | Graph stack vs momentum | Graph increment vs baseline (95% CI; p+) |
|---|---:|---:|---:|---:|
| development | 71 | +0.32% (p 0.040) | +0.33% (p 0.077) | +0.01% ([-0.48%, +0.40%]; p+ 0.519) |
| validation | 24 | -0.35% (p 0.738) | -0.13% (p 0.647) | +0.21% ([-0.48%, +0.89%]; p+ 0.288) |
| holdout | 33 | +1.32% (p <0.001) | +0.63% (p 0.008) | -0.68% ([-1.25%, -0.13%]; p+ 0.993) |
| all | 128 | +0.45% (p 0.031) | +0.32% (p 0.034) | -0.13% ([-0.49%, +0.20%]; p+ 0.766) |

## Split detail

| Candidate | Split | Net CAGR | Net Sharpe | Max DD | Net excess/mo | p1 | vs momentum/mo | p1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Edge weight ridge → PageRank | development | +23.83% | +1.28 | -22.49% | +0.16% | 0.132 | +0.37% | 0.058 |
| Edge weight ridge → PageRank | validation | +4.82% | +0.34 | -16.71% | +0.28% | 0.213 | -0.08% | 0.561 |
| Edge weight ridge → PageRank | holdout | +22.24% | +1.53 | -11.26% | -0.04% | 0.544 | -0.93% | 0.814 |
| Edge weight ridge → PageRank (top-3) | development | +21.18% | +1.13 | -22.52% | -0.01% | 0.536 | +0.20% | 0.250 |
| Edge weight ridge → PageRank (top-3) | validation | +2.18% | +0.20 | -20.18% | +0.08% | 0.398 | -0.28% | 0.732 |
| Edge weight ridge → PageRank (top-3) | holdout | +23.59% | +1.53 | -11.75% | +0.06% | 0.420 | -0.83% | 0.823 |
| Edge weight LightGBM → PageRank | development | +23.05% | +1.22 | -22.76% | +0.12% | 0.257 | +0.33% | 0.062 |
| Edge weight LightGBM → PageRank | validation | +1.86% | +0.19 | -18.29% | +0.04% | 0.463 | -0.33% | 0.789 |
| Edge weight LightGBM → PageRank | holdout | +23.19% | +1.47 | -10.79% | +0.04% | 0.461 | -0.85% | 0.799 |
| Edge weight ridge Δ PageRank | development | +15.24% | +0.86 | -25.73% | -0.44% | 0.994 | -0.23% | 0.799 |
| Edge weight ridge Δ PageRank | validation | -3.44% | -0.10 | -23.17% | -0.40% | 0.830 | -0.76% | 0.930 |
| Edge weight ridge Δ PageRank | holdout | +12.59% | +1.17 | -10.90% | -0.77% | 0.947 | -1.66% | 0.981 |
| Direct return ridge | development | +21.44% | +0.96 | -22.97% | +0.08% | 0.400 | +0.28% | 0.079 |
| Direct return ridge | validation | -4.61% | -0.02 | -33.64% | -0.30% | 0.645 | -0.66% | 0.934 |
| Direct return ridge | holdout | +39.54% | +1.30 | -17.91% | +1.34% | 0.091 | +0.45% | 0.047 |
| Direct return ridge (rolling 48) | development | +21.73% | +0.94 | -25.06% | +0.12% | 0.368 | +0.32% | 0.086 |
| Direct return ridge (rolling 48) | validation | +1.55% | +0.19 | -28.71% | +0.25% | 0.391 | -0.11% | 0.583 |
| Direct return ridge (rolling 48) | holdout | +33.44% | +1.27 | -16.71% | +0.87% | 0.153 | -0.02% | 0.519 |
| Direct return ridge (rank target) | development | +20.03% | +1.01 | -22.26% | -0.07% | 0.610 | +0.14% | 0.299 |
| Direct return ridge (rank target) | validation | +2.22% | +0.21 | -20.14% | +0.06% | 0.442 | -0.30% | 0.749 |
| Direct return ridge (rank target) | holdout | +32.28% | +1.41 | -12.65% | +0.74% | 0.131 | -0.16% | 0.639 |
| Direct return ridge (rolling, rank) | development | +19.09% | +0.93 | -25.43% | -0.12% | 0.659 | +0.09% | 0.412 |
| Direct return ridge (rolling, rank) | validation | -1.20% | +0.04 | -24.39% | -0.16% | 0.624 | -0.53% | 0.894 |
| Direct return ridge (rolling, rank) | holdout | +30.77% | +1.41 | -12.61% | +0.62% | 0.176 | -0.28% | 0.632 |
| Direct return LightGBM | development | +17.98% | +0.87 | -26.77% | -0.18% | 0.760 | +0.03% | 0.459 |
| Direct return LightGBM | validation | -2.02% | -0.01 | -25.40% | -0.26% | 0.786 | -0.63% | 0.991 |
| Direct return LightGBM | holdout | +37.95% | +1.47 | -10.92% | +1.13% | 0.078 | +0.23% | 0.333 |
| Direct return LightGBM (rolling 48) | development | +22.20% | +1.06 | -24.41% | +0.10% | 0.325 | +0.30% | 0.129 |
| Direct return LightGBM (rolling 48) | validation | -12.63% | -0.58 | -33.80% | -1.20% | 1.000 | -1.57% | 1.000 |
| Direct return LightGBM (rolling 48) | holdout | +37.53% | +1.52 | -12.89% | +1.09% | 0.056 | +0.19% | 0.425 |
| Baseline + graph residual stack | development | +21.79% | +0.94 | -23.75% | +0.12% | 0.358 | +0.33% | 0.077 |
| Baseline + graph residual stack | validation | +1.36% | +0.19 | -31.12% | +0.23% | 0.397 | -0.13% | 0.644 |
| Baseline + graph residual stack | holdout | +42.25% | +1.36 | -20.73% | +1.53% | 0.061 | +0.63% | 0.005 |

## Verdict

FAIL: no candidate clears the gate on the holdout.

## Caveats

- This is a retrospective search on folds that have already been inspected; a pass is exploratory.
- The 200-name cohort is not re-scored here.
- The lead-lag graph is correlational; edge weights are not causal effects.
- Borrow, impact, and tax costs are omitted.
