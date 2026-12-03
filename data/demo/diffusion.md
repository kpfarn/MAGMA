# Graph diffusion (beta) — 2026-12-02

Universe: **100 names**; graph window 126d, `min_t=2.5`, 169 directed edges.  
Scenarios: **20 largest cross-sectional shock days** in the trailing window, propagated 3 hops (`decay=0.5`, `alpha=0.65`).  
Direct/diffused SNR correlation: **+0.59** (the directed cascade shifts rankings beyond raw shock returns).

## Highest diffusion confidence

| Rank | Ticker | Confidence | Mean diffused | Cascade impulse | Positive scenarios | SNR |
|---:|---|---:|---:|---:|---:|---:|
| 1 | KO | 1.00 | +0.55% | +0.30% | 85% | +0.86 |
| 2 | MA | 0.92 | +0.42% | +0.00% | 80% | +0.75 |
| 3 | PEP | 0.90 | +0.38% | +0.00% | 80% | +0.71 |
| 4 | ACN | 0.90 | +0.82% | +0.00% | 80% | +0.71 |
| 5 | PG | 0.89 | +0.42% | +0.00% | 80% | +0.69 |
| 6 | MRK | 0.78 | +0.58% | +0.00% | 75% | +0.53 |
| 7 | ISRG | 0.73 | +0.72% | +0.46% | 70% | +0.48 |
| 8 | IBM | 0.71 | +0.35% | +0.00% | 75% | +0.39 |
| 9 | WMT | 0.70 | +0.27% | +0.00% | 70% | +0.41 |
| 10 | UBER | 0.68 | +0.33% | +0.00% | 70% | +0.38 |

## Lowest diffusion confidence

| Low rank | Ticker | Confidence | Mean diffused | Cascade impulse | Positive scenarios | SNR |
|---:|---|---:|---:|---:|---:|---:|
| 1 | CAT | 0.00 | -1.67% | -1.29% | 25% | -0.50 |
| 2 | VRT | 0.01 | -2.19% | -0.78% | 25% | -0.48 |
| 3 | TER | 0.02 | -2.40% | -1.35% | 25% | -0.47 |
| 4 | CIEN | 0.02 | -1.58% | -0.51% | 20% | -0.42 |
| 5 | GLW | 0.02 | -2.52% | -1.82% | 25% | -0.46 |
| 6 | COHR | 0.03 | -1.69% | -0.20% | 20% | -0.40 |
| 7 | PM | 0.03 | -0.68% | -1.11% | 20% | -0.40 |
| 8 | WDC | 0.03 | -1.98% | -0.97% | 25% | -0.44 |
| 9 | LITE | 0.04 | -2.15% | -1.04% | 20% | -0.38 |
| 10 | KLAC | 0.05 | -2.83% | -2.43% | 30% | -0.46 |

## Caveat

Graph proxy, not a calibrated return distribution. Shock scenarios are historical high-dispersion days from the trailing window, and propagation is linear over correlational lead-lag edges. Treat the confidence score as a research ranking, not a buy list.
