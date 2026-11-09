# Future-link v2 — edge weights and a direct return bridge

Generated 2026-11-09T18:24:00+00:00; 128 folds (2016-02-02 → 2026-09-11), up to 200 names, top 20, 10 bps long-side cost.

## What this version uses

- **Edge target:** next-month lead-lag correlation weight (continuous), not a binary edge.
- **Edge models:** separate retention and formation regressors. Ridge is the primary model; LightGBM is a secondary nonlinear check. Training is walk-forward on completed transitions.
- **Weighted forecast graph:** predicted retention + formation weights. Scores use PageRank of the weighted graph, a top-3 sparsified variant, and the weighted Δ PageRank.
- **Direct return bridge:** walk-forward cross-sectional ridge/LightGBM on graph-derived node features: expected PageRank, centrality change, expected in/out degree, current degree, weight to top-10 leaders, neighbour momentum/risk, momentum, low-vol, low-downside, and resilience.
- **Unchanged:** point-in-time universe, 126-session graph, 21-session horizon, top-20 equal-weight long-only, 10/25 bps costs.

**Not used in this pass:** sector/supply-chain/news graphs, GNNs, a new universe or horizon, long-short/sector-neutral portfolios, or borrow/impact costs.

## Gate results

Promotion requires holdout incremental net excess vs momentum ≥ +0.30%/mo, one-sided p < 0.05, deflated Sharpe ≥ 0.95, style-neutral alpha t ≥ 1.645, and positive development/validation.

| Candidate | Dev vs momentum | Val vs momentum | Holdout vs momentum | p1 | Alpha t | DSR | Verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| Edge weight ridge → PageRank | +0.04% | +0.28% | -1.73% | 0.932 | -1.99 | 0.000 | **fail** |
| Edge weight ridge → PageRank (top-3) | -0.08% | -0.19% | -1.56% | 0.893 | -1.53 | 0.000 | **fail** |
| Edge weight LightGBM → PageRank | +0.14% | +0.04% | -1.36% | 0.860 | -0.52 | 0.003 | **fail** |
| Edge weight ridge Δ PageRank | -0.72% | -0.21% | -1.65% | 0.959 | -0.16 | 0.000 | **fail** |
| Direct return ridge | -0.52% | -0.03% | -0.65% | 0.903 | -1.07 | 0.029 | **fail** |
| Direct return ridge (rolling 48) | -0.36% | -0.23% | -0.87% | 0.999 | -0.40 | 0.018 | **fail** |
| Direct return ridge (rank target) | -0.42% | -0.65% | -0.67% | 0.868 | -0.71 | 0.039 | **fail** |
| Direct return ridge (rolling, rank) | -0.73% | -1.02% | -0.81% | 0.937 | +0.28 | 0.021 | **fail** |
| Direct return LightGBM | +0.35% | +0.12% | +0.25% | 0.402 | +2.35 | 0.594 | **fail** |
| Direct return LightGBM (rolling 48) | +0.38% | +0.46% | -0.03% | 0.527 | +1.36 | 0.191 | **fail** |

## Split detail

| Candidate | Split | Net CAGR | Net Sharpe | Max DD | Net excess/mo | p1 | vs momentum/mo | p1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Edge weight ridge → PageRank | development | +21.36% | +1.09 | -27.79% | +0.13% | 0.241 | +0.04% | 0.457 |
| Edge weight ridge → PageRank | validation | +7.01% | +0.45 | -18.15% | +0.36% | 0.212 | +0.28% | 0.313 |
| Edge weight ridge → PageRank | holdout | +12.19% | +0.96 | -9.78% | -0.48% | 0.951 | -1.73% | 0.932 |
| Edge weight ridge → PageRank (top-3) | development | +19.70% | +1.02 | -25.89% | +0.01% | 0.475 | -0.08% | 0.617 |
| Edge weight ridge → PageRank (top-3) | validation | +1.43% | +0.16 | -17.61% | -0.11% | 0.634 | -0.19% | 0.658 |
| Edge weight ridge → PageRank (top-3) | holdout | +14.22% | +1.02 | -9.42% | -0.32% | 0.801 | -1.56% | 0.893 |
| Edge weight LightGBM → PageRank | development | +22.54% | +1.10 | -28.07% | +0.23% | 0.139 | +0.14% | 0.294 |
| Edge weight LightGBM → PageRank | validation | +3.70% | +0.27 | -18.00% | +0.11% | 0.403 | +0.04% | 0.471 |
| Edge weight LightGBM → PageRank | holdout | +17.13% | +1.32 | -9.06% | -0.12% | 0.638 | -1.36% | 0.860 |
| Edge weight ridge Δ PageRank | development | +10.92% | +0.64 | -33.12% | -0.63% | 0.994 | -0.72% | 0.967 |
| Edge weight ridge Δ PageRank | validation | +1.30% | +0.16 | -14.22% | -0.13% | 0.629 | -0.21% | 0.635 |
| Edge weight ridge Δ PageRank | holdout | +13.44% | +1.23 | -8.48% | -0.41% | 0.862 | -1.65% | 0.959 |
| Direct return ridge | development | +12.95% | +0.67 | -31.95% | -0.43% | 0.906 | -0.52% | 0.921 |
| Direct return ridge | validation | -0.18% | +0.15 | -29.33% | +0.05% | 0.481 | -0.03% | 0.556 |
| Direct return ridge | holdout | +24.10% | +0.93 | -19.28% | +0.60% | 0.283 | -0.65% | 0.903 |
| Direct return ridge (rolling 48) | development | +14.33% | +0.68 | -38.93% | -0.28% | 0.795 | -0.36% | 0.840 |
| Direct return ridge (rolling 48) | validation | -2.34% | +0.07 | -26.91% | -0.15% | 0.554 | -0.23% | 0.651 |
| Direct return ridge (rolling 48) | holdout | +21.30% | +0.87 | -26.83% | +0.38% | 0.360 | -0.87% | 0.999 |
| Direct return ridge (rank target) | development | +14.70% | +0.78 | -27.01% | -0.34% | 0.861 | -0.42% | 0.994 |
| Direct return ridge (rank target) | validation | -4.70% | -0.13 | -26.92% | -0.57% | 0.839 | -0.65% | 0.991 |
| Direct return ridge (rank target) | holdout | +24.98% | +1.09 | -16.24% | +0.58% | 0.239 | -0.67% | 0.868 |
| Direct return ridge (rolling, rank) | development | +10.35% | +0.58 | -32.96% | -0.64% | 0.990 | -0.73% | 0.952 |
| Direct return ridge (rolling, rank) | validation | -9.92% | -0.28 | -30.54% | -0.94% | 0.899 | -1.02% | 0.918 |
| Direct return ridge (rolling, rank) | holdout | +23.69% | +1.15 | -10.48% | +0.43% | 0.289 | -0.81% | 0.937 |
| Direct return LightGBM | development | +24.38% | +1.00 | -35.51% | +0.44% | 0.149 | +0.35% | 0.170 |
| Direct return LightGBM | validation | +4.86% | +0.33 | -12.88% | +0.20% | 0.357 | +0.12% | 0.417 |
| Direct return LightGBM | holdout | +40.77% | +2.11 | -10.64% | +1.50% | 0.005 | +0.25% | 0.402 |
| Direct return LightGBM (rolling 48) | development | +24.12% | +0.92 | -38.67% | +0.47% | 0.167 | +0.38% | 0.153 |
| Direct return LightGBM (rolling 48) | validation | +9.70% | +0.62 | -11.59% | +0.54% | 0.161 | +0.46% | 0.324 |
| Direct return LightGBM (rolling 48) | holdout | +35.44% | +1.59 | -10.23% | +1.21% | 0.054 | -0.03% | 0.527 |

## Verdict

FAIL: no v2 candidate clears the gate on the holdout.

## Caveats

- This is a retrospective search on folds that have already been inspected; a pass is exploratory.
- The 200-name cohort is not re-scored here.
- The lead-lag graph is correlational; edge weights are not causal effects.
- Borrow, impact, and tax costs are omitted.
