# Canonical-panel refresh: before/after reconciliation — 2026-10-23

This compares the cached pre-v2 reports with reports regenerated from the canonical v2 panel. It is a data-pipeline reconciliation, not an independent validation or a portfolio recommendation.

## Data coverage and assumptions

| | Pre-v2 cached report | Canonical v2 |
|---|---:|---:|
| Priceable assets | 592 | 592 |
| Canonical security IDs | — | 821 |
| Unpriceable exits charged -100% | 223 | 219 |
| Current / partial-history gaps | 12 | 10 current unpriceable + 5 partial-history |
| Annualized equal-weight delisting overlay | -2.52% | -5.59% |
| Observed price dates | prior report through 2026-10-20 | 2013-01-02 → 2026-10-23 |

V2 resolves reviewed same-issuer ticker aliases, restores two share-class symbols, and holds membership through the next quarterly snapshot. Missing-history zeros and assumed total losses are explicitly flagged; the overlay is a sensitivity assumption, not recovered delisted prices. The v2 benchmark drag is larger partly because the hold interval and exit timing are now represented consistently.

## Long-only recommendation gate

![Slide summary of the refreshed results](../../.local/v2_slide_summary.png)

| Metric | Pre-v2 | Canonical v2 |
|---|---:|---:|
| Top-20 annual return | 10.36% | 5.20% |
| Top-20 Sharpe | 0.39 | 0.20 |
| Equal-weight annual return | 10.66% | 7.20% |
| Equal-weight Sharpe | 0.71 | 0.47 |
| Strategy excess annual return | -0.30% | -2.00% |
| Mean IC | -0.0006 | -0.0004 |

The canonical run still fails the buy-list gate; it does not support presenting the candidates as validated recommendations.

## Graph-feature ranker (100 names)

| Model Sharpe | Pre-v2 | Canonical v2 |
|---|---:|---:|
| Classic baseline | 1.02 | 1.26 |
| Classic + graph | 1.17 | 0.95 |
| Graph only | 1.50 | 1.59 |

On the refreshed run, classic+graph trails the classic baseline and equal-weight. The 100-name cohort is still selected using current liquidity, not point-in-time selection.

## Three-head results

| Model | Pre-v2 spread / Sharpe | Canonical v2 spread / Sharpe |
|---|---:|---:|
| Future link | +0.64% / +0.71 | +0.55% / +0.61 |
| Future link + diffusion | +0.79% / +0.94 | +0.88% / +1.16 |
| Method map 0.5/0.3/0.2 | +0.20% / +0.18 | -0.03% / -0.03 |

Expanded run: 150 names, 90 folds. Future-link + diffusion moved from +0.46% / +0.40 to +0.22% / +0.18. The current 0.5/0.3/0.2 method-map blend moved from -0.31% / -0.34 to -0.19% / -0.19.
The highest canonical-v2 weight-grid point was 0.1/0.2/0.7 (R/F/D), Sharpe +0.43; this is an in-sample grid maximum and is not a weight recommendation.

## Presentation caveats

![Pre-v2 vs canonical-v2 report metrics](../../.local/v2_reconciliation.png)

- Pre-v2 snapshots are preserved in `data/demo/pre_v2_snapshot/`; regenerated reports are the standard files beside this reconciliation.
- This is not a controlled causal comparison: the v2 panel changes security identity handling, missing-price treatment, and quarterly membership/exit timing.
- The current-liquidity-selected cohort, partial-history assumptions, total-loss overlay, and absent transaction/market-impact costs limit the claims. The head ICs remain weak; use the results to describe uncertainty, not to pitch an investable edge.

Other refreshed charts: `.local/heads_ablation.png`, `.local/heads_ablation_expanded.png`, and `.local/heads_ablation_weights.png`.
