# Graph diffusion (beta) — 2026-10-23

Universe: **100 names**; graph window 126d, `min_t=2.5`, 195 directed edges.  
Scenarios: **20 largest cross-sectional shock days** in the trailing window, propagated 3 hops (`decay=0.5`, `alpha=0.65`).  
Direct/diffused SNR correlation: **+0.69** (the directed cascade shifts rankings beyond raw shock returns).

## Highest diffusion confidence

| Rank | Ticker | Confidence | Mean diffused | Cascade impulse | Positive scenarios | SNR |
|---:|---|---:|---:|---:|---:|---:|
| 1 | VLO | 1.00 | +0.57% | +0.62% | 75% | +0.69 |
| 2 | DIS | 0.92 | +0.58% | +0.20% | 70% | +0.62 |
| 3 | AMGN | 0.85 | +0.40% | +0.00% | 65% | +0.57 |
| 4 | TMO | 0.70 | +0.23% | +0.00% | 70% | +0.37 |
| 5 | TJX | 0.70 | +0.27% | +0.39% | 75% | +0.33 |
| 6 | BKNG | 0.68 | +0.27% | +0.21% | 75% | +0.31 |
| 7 | MRNA | 0.68 | +2.51% | +0.00% | 75% | +0.31 |
| 8 | BRK-B | 0.68 | +0.16% | +0.00% | 60% | +0.40 |
| 9 | PM | 0.67 | +0.40% | +0.48% | 70% | +0.33 |
| 10 | PEP | 0.65 | +0.52% | +0.52% | 60% | +0.38 |

## Lowest diffusion confidence

| Low rank | Ticker | Confidence | Mean diffused | Cascade impulse | Positive scenarios | SNR |
|---:|---|---:|---:|---:|---:|---:|
| 1 | APH | 0.00 | -0.34% | +0.00% | 40% | -0.26 |
| 2 | SNPS | 0.03 | -0.17% | +0.00% | 35% | -0.20 |
| 3 | META | 0.04 | -0.79% | -0.61% | 40% | -0.22 |
| 4 | COP | 0.08 | -0.13% | +0.00% | 45% | -0.20 |
| 5 | TER | 0.13 | -0.54% | +0.23% | 50% | -0.18 |
| 6 | BA | 0.14 | -0.73% | -1.36% | 45% | -0.14 |
| 7 | GLW | 0.14 | -0.50% | -0.06% | 45% | -0.13 |
| 8 | GE | 0.14 | -0.70% | -1.04% | 50% | -0.16 |
| 9 | XOM | 0.15 | -0.18% | -0.16% | 45% | -0.13 |
| 10 | ETN | 0.15 | -0.18% | +0.00% | 45% | -0.12 |

## Caveat

Graph proxy, not a calibrated return distribution. Shock scenarios are historical high-dispersion days from the trailing window, and propagation is linear over correlational lead-lag edges. Treat the confidence score as a research ranking, not a buy list.
