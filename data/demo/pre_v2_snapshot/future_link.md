# Future link — 2026-10-23

Universe: **100 names**; 55 monthly graph snapshots, 54 observed transitions.  
Graph: trailing 126d, `min_t=2.5`, `top_k=3`, monthly (`21` trading days).  
Prediction: next monthly graph from walk-forward L2 logistic retention and formation models.  
Δ PageRank compares unweighted current and predicted topologies.

## Link-prediction validation

| Task | Metric | Model | Baseline |
|---|---|---:|---:|
| Retention | ROC AUC | 0.680 | 0.698 |
| Retention | Average precision | 0.649 | 0.666 |
| Retention | Precision @ E | 0.597 | 0.613 |
| Formation | ROC AUC | 0.589 | 0.513 |
| Formation | Average precision | 0.027 | 0.013 |
| Formation | Precision @ E | 0.076 | 0.018 |

E is the number of surviving current edges (retention) or new links (formation) in the next graph. Baselines are current lead strength for retention and Adamic-Adar for formation.

## Next graph

Current graph **196 edges** → predicted future graph **200 edges**: 91 kept, 109 new, 105 dropped. Target counts from validation: 91 retained, 109 new.

### Most rising Δ PageRank

| Rise | Ticker | Rank now → future | Δ PageRank | Leaders + / − | Followers + / − |
|---:|---|---:|---:|---:|---:|
| 1 | NOW | 33 → 1 | +5.763 pp | +1 / −2 | +1 / −2 |
| 2 | ADBE | 20 → 2 | +5.275 pp | +1 / −2 | +1 / −3 |
| 3 | KO | 65 → 6 | +3.211 pp | +1 / −1 | +4 / −0 |
| 4 | IBM | 11 → 5 | +2.190 pp | +0 / −0 | +3 / −0 |
| 5 | CDNS | 18 → 7 | +2.116 pp | +3 / −1 | +2 / −1 |
| 6 | MRK | 78 → 15 | +2.038 pp | +1 / −1 | +3 / −0 |
| 7 | MPWR | 46 → 11 | +1.818 pp | +0 / −0 | +4 / −3 |
| 8 | AMD | 55 → 14 | +1.738 pp | +2 / −0 | +2 / −2 |
| 9 | PFE | 32 → 9 | +1.585 pp | +0 / −0 | +10 / −2 |
| 10 | HON | 30 → 8 | +1.473 pp | +0 / −0 | +1 / −3 |

### Most falling Δ PageRank

| Fall | Ticker | Rank now → future | Δ PageRank | Leaders + / − | Followers + / − |
|---:|---|---:|---:|---:|---:|
| 1 | SCHW | 4 → 27 | -2.392 pp | +2 / −1 | +1 / −3 |
| 2 | LLY | 10 → 42 | -1.702 pp | +1 / −1 | +2 / −2 |
| 3 | SNPS | 12 → 63 | -1.613 pp | +3 / −0 | +0 / −3 |
| 4 | MPC | 14 → 63 | -1.537 pp | +2 / −2 | +0 / −2 |
| 5 | RTX | 13 → 55 | -1.441 pp | +1 / −0 | +1 / −1 |
| 6 | GLW | 3 → 18 | -1.420 pp | +0 / −0 | +2 / −0 |
| 7 | KLAC | 5 → 22 | -1.306 pp | +2 / −0 | +4 / −0 |
| 8 | NXPI | 15 → 47 | -1.302 pp | +3 / −2 | +0 / −2 |
| 9 | TMO | 23 → 63 | -1.208 pp | +0 / −0 | +0 / −2 |
| 10 | NKE | 16 → 46 | -1.199 pp | +1 / −1 | +1 / −3 |

### Top predicted new links

| Follower | Leader | Probability | Leader rank |
|---|---|---:|---:|
| NFLX | SCHW | 0.047 | 4 |
| BKNG | NFLX | 0.044 | 34 |
| CVX | PFE | 0.043 | 32 |
| KLAC | UNH | 0.043 | 6 |
| WDC | TMUS | 0.040 | 1 |
| MPC | PFE | 0.040 | 32 |
| PEP | KLAC | 0.040 | 5 |
| JNJ | GLW | 0.039 | 3 |
| NVDA | UNH | 0.038 | 6 |
| STX | TMUS | 0.038 | 1 |

### Current links most at risk

| Follower | Leader | Retention probability | Current weight |
|---|---|---:|---:|
| GILD | GOOG | 0.399 | 0.220 |
| DHR | ISRG | 0.400 | 0.221 |
| LIN | NVDA | 0.402 | 0.223 |
| WMT | WFC | 0.404 | 0.231 |
| AMAT | APH | 0.405 | 0.230 |
| MU | AXP | 0.405 | 0.233 |
| GOOGL | VLO | 0.406 | 0.234 |
| GOOG | MA | 0.407 | 0.234 |
| BKNG | VZ | 0.408 | 0.233 |
| GS | META | 0.408 | 0.224 |

## Retention drivers

Standardized logistic coefficients (positive = more likely):

| Feature | Coefficient |
|---|---:|
| weight | +0.125 |
| log_in_degree | +0.025 |
| pagerank_leader | +0.024 |
| adamic_adar_followers | +0.018 |
| cosine_followers | +0.014 |
| adamic_adar_leaders | +0.012 |
| persistence_3 | +0.012 |
| cosine_leaders | +0.012 |
| log_two_hop | +0.009 |
| weight_delta | +0.004 |
| log_out_degree | +0.003 |
| pagerank_follower | +0.002 |
| edge | +0.000 |
| reverse_edge | +0.000 |

## Formation drivers

Standardized logistic coefficients (positive = more likely):

| Feature | Coefficient |
|---|---:|
| weight_delta | -0.061 |
| persistence_3 | +0.057 |
| reverse_edge | -0.025 |
| log_in_degree | +0.022 |
| log_two_hop | +0.022 |
| pagerank_leader | +0.013 |
| cosine_leaders | +0.011 |
| adamic_adar_followers | +0.011 |
| cosine_followers | +0.009 |
| adamic_adar_leaders | +0.009 |
| log_out_degree | -0.002 |
| pagerank_follower | -0.001 |
| weight | +0.000 |
| edge | +0.000 |

## Caveat

Graph proxy, not a validated signal. Historical validation uses overlapping trailing windows, so next-month links are highly persistent and the task is easier than an independent out-of-sample test. The 100-name universe is a current liquidity snapshot, the lead-lag graph is correlational, and the predicted graph is a topology forecast rather than a buy list.
