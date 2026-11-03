# Graph-feature ablation — 2026-10-23

Universe: **100 names** (current liquidity snapshot; 100 members at as-of).  
Graph: trailing 126d, monthly, `min_t=2.5`, `top_k=3`, `margin=0.05`.  
Trade: top 20 equal-weight, rebalance every 21 days, 5.0 bps cost.  
Window: 2023-03-21 → 2026-10-23.

## Long-only result

| Model | Ann | Vol | Sharpe | Max DD | Excess vs EW | IC |
|---|---:|---:|---:|---:|---:|---:|
| Baseline (classic) | 32.36% | 25.75% | 1.26 | -24.72% | +3.54% | +0.0118 |
| Classic + graph | 24.95% | 26.17% | 0.95 | -25.37% | -3.88% | +0.0039 |
| Graph only | 26.47% | 16.60% | 1.59 | -18.48% | -2.35% | -0.0003 |
| Equal-weight index | 28.83% | 15.25% | 1.89 | -19.23% | — | — |

## Caveat

First pass on the current 100-name liquidity snapshot with point-in-time membership. The selection of the 100 names is not point-in-time, the sample starts in 2021, and the graph features are monthly. This is a screen, not investment advice.
