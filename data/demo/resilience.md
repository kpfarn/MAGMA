# Causal resilience (beta) — 2026-12-03

Universe: **100 names**; graph window 126d, `min_t=2.5`, 168 directed edges.<br>
Method: beta-weighted market-shock seed → personalized PageRank on the reverse lead-lag graph → shock exposure. Lower exposure = more resilient.<br>
Beta/exposure correlation: **+0.36** (the graph adds information beyond beta).

## Most resilient

| Rank | Ticker | Beta | Shock exposure | Resilience |
|---:|---|---:|---:|---:|
| 1 | ACN | -0.45 | 0.29% | 1.00 |
| 2 | PEP | -0.29 | 0.29% | 1.00 |
| 3 | PG | -0.25 | 0.29% | 1.00 |
| 4 | WMT | -0.17 | 0.29% | 1.00 |
| 5 | MA | -0.01 | 0.29% | 1.00 |
| 6 | INTU | +0.07 | 0.30% | 1.00 |
| 7 | MRK | +0.07 | 0.30% | 1.00 |
| 8 | CRM | +0.10 | 0.30% | 0.99 |
| 9 | IBM | +0.30 | 0.33% | 0.99 |
| 10 | JPM | +0.38 | 0.34% | 0.98 |

## Most fragile

| Fragile rank | Ticker | Beta | Shock exposure | Resilience |
|---:|---|---:|---:|---:|
| 1 | ETN | +1.68 | 3.18% | 0.00 |
| 2 | SNDK | +2.71 | 2.82% | 0.12 |
| 3 | ANET | +2.10 | 2.70% | 0.17 |
| 4 | WDC | +2.88 | 2.65% | 0.18 |
| 5 | GEV | +1.66 | 2.36% | 0.28 |
| 6 | HD | +0.10 | 2.22% | 0.33 |
| 7 | T | -0.30 | 2.08% | 0.38 |
| 8 | AMGN | +0.18 | 1.91% | 0.44 |
| 9 | AMZN | +0.67 | 1.88% | 0.45 |
| 10 | INTC | +2.97 | 1.87% | 0.45 |

## Caveat

Graph proxy, not causal identification. The lead-lag graph is correlational, the shock seed is a beta approximation, and there is no DAG/do-calculus here. This is a research ranking, not a buy list or a validated strategy.
