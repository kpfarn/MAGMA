# Graph-feature ablation — 2026-11-24

Universe: **100 names** (current liquidity snapshot; 100 members at as-of).  
Graph: trailing 126d, monthly, `min_t=2.5`, `top_k=3`, `margin=0.05`.  
Trade: top 20 equal-weight, rebalance every 21 days, 5.0 bps cost.  
Window: 2026-08-18 → 2026-11-24.

## Long-only result

| Model | Ann | Vol | Sharpe | Max DD | Excess vs EW | IC |
|---|---:|---:|---:|---:|---:|---:|
| Baseline (classic) | -55.92% | 48.22% | -1.16 | -28.22% | -21.40% | -0.0269 |
| Classic + graph | -58.50% | 53.33% | -1.10 | -30.81% | -23.98% | -0.0309 |
| Graph only | -37.15% | 30.54% | -1.22 | -18.02% | -2.63% | +0.0244 |
| Equal-weight index | -34.52% | 25.56% | -1.35 | -17.16% | — | — |

## Caveat

First pass on the current 100-name liquidity snapshot with point-in-time membership. The selection of the 100 names is not point-in-time, the sample starts in 2021, and the graph features are monthly. This is a screen, not investment advice.
