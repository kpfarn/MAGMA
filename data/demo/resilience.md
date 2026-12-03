# Causal resilience (beta) — 2026-12-02

Universe: **100 names**; graph window 126d, `min_t=2.5`, 169 directed edges.<br>
Method: beta-weighted market-shock seed → personalized PageRank on the reverse lead-lag graph → shock exposure. Lower exposure = more resilient.<br>
Beta/exposure correlation: **+0.26** (the graph adds information beyond beta).

## Most resilient

| Rank | Ticker | Beta | Shock exposure | Resilience |
|---:|---|---:|---:|---:|
| 1 | ACN | -0.43 | 0.28% | 1.00 |
| 2 | COST | -0.28 | 0.28% | 1.00 |
| 3 | PEP | -0.27 | 0.28% | 1.00 |
| 4 | CVX | -0.24 | 0.28% | 1.00 |
| 5 | PG | -0.23 | 0.28% | 1.00 |
| 6 | WMT | -0.16 | 0.28% | 1.00 |
| 7 | MA | +0.01 | 0.28% | 1.00 |
| 8 | INTU | +0.09 | 0.29% | 1.00 |
| 9 | MRK | +0.10 | 0.29% | 1.00 |
| 10 | CRM | +0.13 | 0.30% | 0.99 |

## Most fragile

| Fragile rank | Ticker | Beta | Shock exposure | Resilience |
|---:|---|---:|---:|---:|
| 1 | BRK-B | -0.04 | 3.39% | 0.00 |
| 2 | NXPI | +1.57 | 2.16% | 0.40 |
| 3 | AMGN | +0.19 | 2.06% | 0.43 |
| 4 | MPWR | +2.48 | 2.03% | 0.44 |
| 5 | MCD | -0.16 | 2.03% | 0.44 |
| 6 | TMO | +0.33 | 2.01% | 0.45 |
| 7 | PLTR | +1.57 | 1.98% | 0.45 |
| 8 | SMCI | +2.79 | 1.98% | 0.46 |
| 9 | AVGO | +1.66 | 1.95% | 0.46 |
| 10 | AMZN | +0.69 | 1.91% | 0.48 |

## Caveat

Graph proxy, not causal identification. The lead-lag graph is correlational, the shock seed is a beta approximation, and there is no DAG/do-calculus here. This is a research ranking, not a buy list or a validated strategy.
