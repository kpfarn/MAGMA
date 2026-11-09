# Graph diffusion (beta) — 2026-10-23

Universe: **100 names**; graph window 126d, `min_t=2.5`, 196 directed edges.  
Scenarios: **20 largest cross-sectional shock days** in the trailing window, propagated 3 hops (`decay=0.5`, `alpha=0.65`).  
Direct/diffused SNR correlation: **+0.66** (the directed cascade shifts rankings beyond raw shock returns).

## Highest diffusion confidence

| Rank | Ticker | Confidence | Mean diffused | Cascade impulse | Positive scenarios | SNR |
|---:|---|---:|---:|---:|---:|---:|
| 1 | MPC | 1.00 | +0.77% | +0.79% | 80% | +0.84 |
| 2 | VLO | 0.89 | +0.64% | +0.65% | 75% | +0.72 |
| 3 | TMO | 0.76 | +0.31% | +0.00% | 75% | +0.52 |
| 4 | AMGN | 0.74 | +0.39% | +0.00% | 65% | +0.56 |
| 5 | BKNG | 0.70 | +0.34% | +0.28% | 75% | +0.42 |
| 6 | DIS | 0.69 | +0.49% | +0.13% | 70% | +0.45 |
| 7 | PM | 0.60 | +0.34% | +0.37% | 70% | +0.32 |
| 8 | PEP | 0.60 | +0.53% | +0.55% | 60% | +0.39 |
| 9 | GOOGL | 0.59 | +0.39% | +0.45% | 60% | +0.37 |
| 10 | MRNA | 0.58 | +2.29% | +0.00% | 70% | +0.28 |

## Lowest diffusion confidence

| Low rank | Ticker | Confidence | Mean diffused | Cascade impulse | Positive scenarios | SNR |
|---:|---|---:|---:|---:|---:|---:|
| 1 | SNPS | 0.00 | -0.25% | +0.00% | 30% | -0.29 |
| 2 | META | 0.11 | -0.72% | -0.47% | 40% | -0.20 |
| 3 | COP | 0.14 | -0.12% | +0.00% | 45% | -0.19 |
| 4 | APH | 0.16 | -0.20% | +0.00% | 45% | -0.17 |
| 5 | WMT | 0.17 | -0.22% | -0.27% | 45% | -0.15 |
| 6 | WFC | 0.18 | -0.24% | -0.46% | 40% | -0.09 |
| 7 | XOM | 0.19 | -0.07% | -0.05% | 40% | -0.08 |
| 8 | NVDA | 0.19 | -0.09% | +0.00% | 40% | -0.08 |
| 9 | BA | 0.20 | -0.60% | -1.06% | 45% | -0.11 |
| 10 | PG | 0.20 | -0.15% | -0.37% | 45% | -0.10 |

## Caveat

Graph proxy, not a calibrated return distribution. Shock scenarios are historical high-dispersion days from the trailing window, and propagation is linear over correlational lead-lag edges. Treat the confidence score as a research ranking, not a buy list.
