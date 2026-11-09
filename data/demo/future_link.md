# Future link — 2026-10-23

Universe: **100 names**; 55 monthly graph snapshots, 54 observed transitions.  
Graph: trailing 126d, `min_t=2.5`, `top_k=3`, monthly (`21` trading days).  
Prediction: next monthly graph from walk-forward L2 logistic retention and formation models.  
Δ PageRank compares unweighted current and predicted topologies.

## Link-prediction validation

| Task | Metric | Model | Baseline |
|---|---|---:|---:|
| Retention | ROC AUC | 0.677 | 0.696 |
| Retention | Average precision | 0.645 | 0.663 |
| Retention | Precision @ E | 0.587 | 0.610 |
| Formation | ROC AUC | 0.588 | 0.514 |
| Formation | Average precision | 0.027 | 0.013 |
| Formation | Precision @ E | 0.074 | 0.019 |

E is the number of surviving current edges (retention) or new links (formation) in the next graph. Baselines are current lead strength for retention and Adamic-Adar for formation.

## Next graph

Current graph **195 edges** → predicted future graph **204 edges**: 93 kept, 111 new, 102 dropped. Target counts from validation: 93 retained, 111 new.

### Most rising Δ PageRank

| Rise | Ticker | Rank now → future | Δ PageRank | Leaders + / − | Followers + / − |
|---:|---|---:|---:|---:|---:|
| 1 | UNH | 7 → 1 | +4.724 pp | +0 / −0 | +3 / −1 |
| 2 | AMD | 54 → 5 | +3.943 pp | +1 / −1 | +3 / −2 |
| 3 | NEE | 8 → 4 | +2.188 pp | +0 / −2 | +3 / −3 |
| 4 | FTNT | 6 → 2 | +2.082 pp | +1 / −0 | +0 / −2 |
| 5 | DHR | 18 → 7 | +1.998 pp | +2 / −2 | +2 / −1 |
| 6 | HON | 23 → 9 | +1.811 pp | +0 / −0 | +1 / −3 |
| 7 | NOW | 34 → 12 | +1.627 pp | +1 / −1 | +1 / −2 |
| 8 | AMAT | 51 → 16 | +1.621 pp | +0 / −1 | +6 / −1 |
| 9 | TJX | 21 → 10 | +1.519 pp | +1 / −1 | +1 / −0 |
| 10 | MPWR | 43 → 17 | +1.442 pp | +0 / −0 | +7 / −3 |

### Most falling Δ PageRank

| Fall | Ticker | Rank now → future | Δ PageRank | Leaders + / − | Followers + / − |
|---:|---|---:|---:|---:|---:|
| 1 | GLW | 3 → 26 | -2.092 pp | +0 / −0 | +2 / −0 |
| 2 | COP | 11 → 57 | -1.915 pp | +3 / −0 | +0 / −2 |
| 3 | KLAC | 4 → 24 | -1.664 pp | +2 / −0 | +5 / −1 |
| 4 | SCHW | 5 → 23 | -1.631 pp | +1 / −0 | +1 / −3 |
| 5 | BKNG | 14 → 50 | -1.453 pp | +2 / −1 | +0 / −1 |
| 6 | NKE | 15 → 49 | -1.387 pp | +1 / −1 | +1 / −3 |
| 7 | TMO | 22 → 63 | -1.186 pp | +0 / −0 | +0 / −2 |
| 8 | RTX | 13 → 30 | -1.062 pp | +1 / −0 | +1 / −1 |
| 9 | SNPS | 25 → 63 | -1.056 pp | +3 / −0 | +0 / −3 |
| 10 | NXPI | 20 → 40 | -1.050 pp | +3 / −2 | +0 / −2 |

### Top predicted new links

| Follower | Leader | Probability | Leader rank |
|---|---|---:|---:|
| NFLX | SCHW | 0.047 | 5 |
| BKNG | NFLX | 0.043 | 31 |
| CVX | PFE | 0.043 | 28 |
| KLAC | UNH | 0.042 | 7 |
| WDC | TMUS | 0.041 | 1 |
| PEP | KLAC | 0.040 | 4 |
| JNJ | GLW | 0.039 | 3 |
| NVDA | UNH | 0.038 | 7 |
| STX | TMUS | 0.038 | 1 |
| HD | KLAC | 0.038 | 4 |

### Current links most at risk

| Follower | Leader | Retention probability | Current weight |
|---|---|---:|---:|
| GILD | GOOG | 0.399 | 0.222 |
| DHR | ISRG | 0.400 | 0.222 |
| LIN | NVDA | 0.401 | 0.221 |
| AMAT | APH | 0.402 | 0.229 |
| MU | AXP | 0.403 | 0.232 |
| WMT | WFC | 0.403 | 0.232 |
| LIN | CDNS | 0.405 | 0.224 |
| NEE | VLO | 0.406 | 0.229 |
| BKNG | VZ | 0.407 | 0.232 |
| CAT | AMAT | 0.407 | 0.228 |

## Retention drivers

Standardized logistic coefficients (positive = more likely):

| Feature | Coefficient |
|---|---:|
| weight | +0.125 |
| pagerank_leader | +0.022 |
| log_in_degree | +0.022 |
| adamic_adar_followers | +0.018 |
| persistence_3 | +0.015 |
| cosine_followers | +0.015 |
| adamic_adar_leaders | +0.010 |
| cosine_leaders | +0.010 |
| log_two_hop | +0.009 |
| pagerank_follower | +0.002 |
| log_out_degree | +0.001 |
| weight_delta | +0.000 |
| edge | +0.000 |
| reverse_edge | +0.000 |

## Formation drivers

Standardized logistic coefficients (positive = more likely):

| Feature | Coefficient |
|---|---:|
| weight_delta | -0.060 |
| persistence_3 | +0.057 |
| reverse_edge | -0.025 |
| log_in_degree | +0.024 |
| log_two_hop | +0.019 |
| pagerank_leader | +0.014 |
| cosine_leaders | +0.012 |
| adamic_adar_followers | +0.010 |
| adamic_adar_leaders | +0.010 |
| cosine_followers | +0.009 |
| log_out_degree | -0.002 |
| pagerank_follower | -0.000 |
| weight | +0.000 |
| edge | +0.000 |

## Caveat

Graph proxy, not a validated signal. Historical validation uses overlapping trailing windows, so next-month links are highly persistent and the task is easier than an independent out-of-sample test. The 100-name universe is a current liquidity snapshot, the lead-lag graph is correlational, and the predicted graph is a topology forecast rather than a buy list.
