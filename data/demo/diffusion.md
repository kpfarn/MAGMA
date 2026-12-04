# Graph diffusion (beta) — 2026-12-03

Universe: **100 names**; graph window 126d, `min_t=2.5`, 168 directed edges.  
Scenarios: **20 largest cross-sectional shock days** in the trailing window, propagated 3 hops (`decay=0.5`, `alpha=0.65`).  
Direct/diffused SNR correlation: **+0.58** (the directed cascade shifts rankings beyond raw shock returns).

## Highest diffusion confidence

| Rank | Ticker | Confidence | Mean diffused | Cascade impulse | Positive scenarios | SNR |
|---:|---|---:|---:|---:|---:|---:|
| 1 | KO | 1.00 | +0.68% | +0.39% | 85% | +0.84 |
| 2 | PG | 0.98 | +0.46% | +0.00% | 85% | +0.81 |
| 3 | MA | 0.96 | +0.45% | +0.00% | 80% | +0.82 |
| 4 | PEP | 0.93 | +0.41% | +0.00% | 80% | +0.76 |
| 5 | ACN | 0.91 | +0.84% | +0.00% | 80% | +0.72 |
| 6 | MRK | 0.83 | +0.62% | +0.00% | 80% | +0.57 |
| 7 | ISRG | 0.82 | +0.87% | +0.59% | 75% | +0.60 |
| 8 | IBM | 0.77 | +0.45% | +0.00% | 80% | +0.47 |
| 9 | AMGN | 0.75 | +1.01% | +0.55% | 80% | +0.42 |
| 10 | WMT | 0.70 | +0.27% | +0.00% | 70% | +0.42 |

## Lowest diffusion confidence

| Low rank | Ticker | Confidence | Mean diffused | Cascade impulse | Positive scenarios | SNR |
|---:|---|---:|---:|---:|---:|---:|
| 1 | CAT | 0.00 | -1.53% | -1.17% | 25% | -0.48 |
| 2 | GLW | 0.00 | -2.62% | -1.66% | 25% | -0.48 |
| 3 | TER | 0.00 | -2.41% | -1.27% | 25% | -0.48 |
| 4 | SNDK | 0.00 | -6.98% | -1.99% | 20% | -0.43 |
| 5 | CIEN | 0.01 | -1.64% | -0.56% | 20% | -0.42 |
| 6 | COHR | 0.03 | -1.68% | -0.12% | 20% | -0.39 |
| 7 | VRT | 0.03 | -2.22% | -1.16% | 25% | -0.43 |
| 8 | LRCX | 0.03 | -3.04% | -2.83% | 25% | -0.42 |
| 9 | LITE | 0.03 | -2.16% | -1.03% | 20% | -0.38 |
| 10 | SMCI | 0.03 | -0.92% | +0.00% | 20% | -0.37 |

## Caveat

Graph proxy, not a calibrated return distribution. Shock scenarios are historical high-dispersion days from the trailing window, and propagation is linear over correlational lead-lag edges. Treat the confidence score as a research ranking, not a buy list.
