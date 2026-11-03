# Causal resilience (beta) — 2026-10-23

Universe: **100 names**; graph window 126d, `min_t=2.5`, 195 directed edges.<br>
Method: beta-weighted market-shock seed → personalized PageRank on the reverse lead-lag graph → shock exposure. Lower exposure = more resilient.<br>
Beta/exposure correlation: **+0.26** (the graph adds information beyond beta).

## Most resilient

| Rank | Ticker | Beta | Shock exposure | Resilience |
|---:|---|---:|---:|---:|
| 1 | COP | -0.92 | 0.18% | 1.00 |
| 2 | MCK | -0.59 | 0.18% | 1.00 |
| 3 | TMUS | -0.36 | 0.18% | 1.00 |
| 4 | MA | -0.18 | 0.18% | 1.00 |
| 5 | BRK-B | -0.10 | 0.18% | 1.00 |
| 6 | CRM | +0.06 | 0.19% | 1.00 |
| 7 | PFE | +0.16 | 0.21% | 0.99 |
| 8 | TMO | +0.27 | 0.22% | 0.99 |
| 9 | ACN | -0.14 | 0.25% | 0.98 |
| 10 | AMGN | +0.52 | 0.25% | 0.98 |

## Most fragile

| Fragile rank | Ticker | Beta | Shock exposure | Resilience |
|---:|---|---:|---:|---:|
| 1 | WDC | +3.20 | 4.11% | 0.00 |
| 2 | ABT | -0.14 | 3.82% | 0.07 |
| 3 | ORCL | +2.48 | 2.86% | 0.32 |
| 4 | NXPI | +2.46 | 2.81% | 0.33 |
| 5 | GS | +1.73 | 2.72% | 0.35 |
| 6 | MS | +1.39 | 2.59% | 0.39 |
| 7 | GILD | +0.31 | 2.27% | 0.47 |
| 8 | NEE | +0.07 | 2.12% | 0.51 |
| 9 | WMT | -0.04 | 2.10% | 0.51 |
| 10 | VLO | -0.36 | 1.93% | 0.55 |

## Caveat

Graph proxy, not causal identification. The lead-lag graph is correlational, the shock seed is a beta approximation, and there is no DAG/do-calculus here. This is a research ranking, not a buy list or a validated strategy.
