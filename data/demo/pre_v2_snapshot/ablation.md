# Graph-feature ablation — 2026-10-23

Universe: **100 names** (current liquidity snapshot; 100 members at as-of).  
Graph: trailing 126d, monthly, `min_t=2.5`, `top_k=3`, `margin=0.05`.  
Trade: top 20 equal-weight, rebalance every 21 days, 5.0 bps cost.  
Window: 2023-03-21 → 2026-10-23.

## Long-only result

| Model | Ann | Vol | Sharpe | Max DD | Excess vs EW | IC |
|---|---:|---:|---:|---:|---:|---:|
| Baseline (classic) | 25.92% | 25.46% | 1.02 | -28.38% | -3.25% | +0.0051 |
| Classic + graph | 30.56% | 26.20% | 1.17 | -27.73% | +1.39% | +0.0114 |
| Graph only | 26.70% | 17.84% | 1.50 | -21.52% | -2.47% | +0.0060 |
| Equal-weight index | 29.16% | 15.29% | 1.91 | -19.47% | — | — |

## Caveat

First pass on the current 100-name liquidity snapshot with point-in-time membership. The selection of the 100 names is not point-in-time, the sample starts in 2021, and the graph features are monthly. This is a screen, not investment advice.
