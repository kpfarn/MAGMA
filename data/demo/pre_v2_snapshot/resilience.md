# Causal resilience (beta) — 2026-10-23

Universe: **100 names**; graph window 126d, `min_t=2.5`, 196 directed edges.  
Method: beta-weighted market-shock seed → personalized PageRank on the reverse lead-lag graph → shock exposure. Lower exposure = more resilient.  
Beta/exposure correlation: **+0.30** (the graph adds information beyond beta).

## Most resilient

| Rank | Ticker | Beta | Shock exposure | Resilience |
|---:|---|---:|---:|---:|
| 1 | COP | -0.88 | 0.19% | 1.00 |
| 2 | MCK | -0.59 | 0.19% | 1.00 |
| 3 | TMUS | -0.35 | 0.19% | 1.00 |
| 4 | MA | -0.19 | 0.19% | 1.00 |
| 5 | CRM | +0.07 | 0.20% | 1.00 |
| 6 | PFE | +0.15 | 0.21% | 0.99 |
| 7 | TMO | +0.26 | 0.22% | 0.99 |
| 8 | AMGN | +0.50 | 0.25% | 0.98 |
| 9 | ACN | -0.14 | 0.26% | 0.98 |
| 10 | SPGI | +0.06 | 0.28% | 0.98 |

## Most fragile

| Fragile rank | Ticker | Beta | Shock exposure | Resilience |
|---:|---|---:|---:|---:|
| 1 | WDC | +3.25 | 3.89% | 0.00 |
| 2 | ABT | -0.15 | 3.41% | 0.13 |
| 3 | ORCL | +2.49 | 2.75% | 0.31 |
| 4 | NXPI | +2.49 | 2.74% | 0.31 |
| 5 | GS | +1.73 | 2.64% | 0.34 |
| 6 | MS | +1.39 | 2.51% | 0.37 |
| 7 | WMT | -0.04 | 2.16% | 0.47 |
| 8 | GILD | +0.31 | 2.08% | 0.49 |
| 9 | GOOGL | +0.96 | 1.81% | 0.56 |
| 10 | BAC | +0.60 | 1.73% | 0.58 |

## Caveat

Graph proxy, not causal identification. The lead-lag graph is correlational, the shock seed is a beta approximation, and there is no DAG/do-calculus here. This is a research ranking, not a buy list or a validated strategy.
