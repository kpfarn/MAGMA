# Lead-lag re-search: leader/lagger definitions

Protocol `lead-lag-search-v1` · generated 2026-11-25T21:19:14.062294+00:00 · data through 2026-10-02.

> **Superseded for leader/lagger selection.** This first pass did not jitter tied scores; its apparent `reverse_pagerank` result was a mega-cap/liquidity artifact. Use `lead_lag_redefine.md` and `lead_lag_peer_robust.md` for the corrected results.

**Gap-filler regime only** (`raw_signal` false), top-10 long-only, 21-session hold, 20 bps round trip, excess over PIT equal-weight. Development + validation is the selection window; holdout is reported. Stage A fixes the graph at 126 sessions, lag 3, top-3 edges, all connections.

| Rank | Definition | Dev % | Val % | Hold % | Pooled % | t | vs random |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | `tail__reverse_pagerank` | 0.464 | 0.418 | 0.747 | 0.518 | 1.170 | 0.817 |
| 2 | `downside__peer_momentum_21` | 0.200 | 0.696 | 0.829 | 0.418 | 1.360 | 0.717 |
| 3 | `rank__reverse_pagerank` | 0.192 | 0.125 | 0.537 | 0.256 | 0.640 | 0.555 |
| 4 | `volume__reverse_pagerank` | 0.110 | -0.203 | 0.623 | 0.170 | 0.500 | 0.469 |
| 5 | `volume__hits_hub` | 0.028 | 0.062 | 0.539 | 0.144 | 0.550 | 0.443 |
| 6 | `range__reverse_pagerank` | 0.215 | 0.218 | -0.154 | 0.136 | 0.400 | 0.435 |
| 7 | `downside__net_lead` | 0.023 | 0.052 | 0.469 | 0.125 | 0.450 | 0.424 |
| 8 | `raw__net_lead` | 0.127 | -0.255 | 0.366 | 0.116 | 0.360 | 0.415 |
| 9 | `volscaled__net_lead` | 0.127 | -0.255 | 0.366 | 0.116 | 0.360 | 0.415 |
| 10 | `ownlag__reverse_pagerank` | 0.250 | 0.142 | -0.343 | 0.104 | 0.370 | 0.403 |
| 11 | `overnight__catchup_1` | -0.156 | 0.365 | 0.647 | 0.104 | 0.240 | 0.403 |
| 12 | `rank__eigenvector` | 0.100 | 0.306 | -0.073 | 0.096 | 0.290 | 0.395 |
| 13 | `downside__out_degree` | 0.064 | -0.116 | 0.329 | 0.092 | 0.340 | 0.391 |
| 14 | `sector__hits_auth` | 0.144 | 0.315 | -0.256 | 0.085 | 0.280 | 0.384 |
| 15 | `downside__catchup_vol` | -0.045 | 0.259 | 0.308 | 0.082 | 0.270 | 0.381 |
| 16 | `downside__hits_hub` | -0.002 | 0.036 | 0.349 | 0.081 | 0.300 | 0.380 |
| 17 | `tail__catchup_5` | -0.201 | 0.692 | 0.391 | 0.074 | 0.100 | 0.373 |
| 18 | `resid__leader_reversal_21` | 0.064 | 0.399 | -0.156 | 0.072 | 0.150 | 0.371 |
| 19 | `downside__catchup_5` | -0.146 | 0.080 | 0.652 | 0.064 | 0.130 | 0.363 |
| 20 | `raw__out_degree` | 0.019 | -0.076 | 0.257 | 0.055 | 0.160 | 0.354 |
| 21 | `volscaled__out_degree` | 0.019 | -0.076 | 0.257 | 0.055 | 0.160 | 0.354 |
| 22 | `raw__out_strength` | -0.007 | -0.013 | 0.252 | 0.048 | 0.130 | 0.347 |
| 23 | `volscaled__out_strength` | -0.007 | -0.013 | 0.252 | 0.048 | 0.130 | 0.347 |
| 24 | `ownlag__catchup_1` | -0.188 | 0.055 | 0.685 | 0.041 | 0.080 | 0.340 |
| 25 | `resid__catchup_1` | -0.168 | -0.080 | 0.723 | 0.040 | 0.080 | 0.339 |
| 26 | `downside__out_strength` | 0.054 | -0.041 | 0.052 | 0.038 | 0.150 | 0.337 |
| 27 | `sector__out_strength` | -0.114 | 0.166 | 0.333 | 0.029 | 0.130 | 0.328 |
| 28 | `sector__out_degree` | -0.177 | 0.228 | 0.464 | 0.029 | 0.130 | 0.328 |
| 29 | `range__eigenvector` | -0.012 | -0.107 | 0.249 | 0.029 | 0.110 | 0.328 |
| 30 | `downside__pagerank` | -0.190 | -0.263 | 0.858 | 0.025 | 0.060 | 0.324 |
| 31 | `downside__catchup_1` | -0.295 | -0.098 | 1.018 | 0.022 | 0.030 | 0.321 |
| 32 | `volume__leader_reversal_21` | -0.041 | 0.054 | 0.169 | 0.021 | 0.050 | 0.320 |
| 33 | `ownlag__leader_reversal_21` | 0.051 | 0.537 | -0.478 | 0.017 | -0.050 | 0.316 |
| 34 | `volume__out_strength` | -0.056 | -0.547 | 0.625 | 0.011 | -0.000 | 0.310 |
| 35 | `volume__out_degree` | -0.122 | -0.557 | 0.821 | 0.011 | 0.010 | 0.310 |
| 36 | `overnight__catchup_5` | -0.031 | -0.048 | 0.159 | 0.007 | -0.110 | 0.306 |
| 37 | `sector__reverse_pagerank` | -0.097 | 0.135 | 0.202 | 0.006 | 0.040 | 0.305 |
| 38 | `ownlag__net_lead` | 0.019 | -0.199 | 0.103 | 0.002 | -0.010 | 0.301 |
| 39 | `range__hits_auth` | 0.098 | 0.372 | -0.558 | 0.001 | -0.020 | 0.300 |
| 40 | `downside__reverse_pagerank` | 0.148 | -0.381 | -0.126 | 0.001 | -0.020 | 0.300 |

## Read

- Definitions positive in development and validation: `tail__reverse_pagerank`, `downside__peer_momentum_21`, `rank__reverse_pagerank`, `volume__hits_hub`, `range__reverse_pagerank`, `downside__net_lead`, `ownlag__reverse_pagerank`, `rank__eigenvector`, `sector__hits_auth`, `resid__leader_reversal_21`, `ownlag__leader_reversal_21`, `range__hits_auth`, `resid__reverse_pagerank`, `overnight__follower_reversal_21`.
- Definitions positive in all three splits: `tail__reverse_pagerank`, `downside__peer_momentum_21`, `rank__reverse_pagerank`, `volume__hits_hub`, `downside__net_lead`.
- Benchmarks: rebound -0.645% (t -1.460), random -0.299% (t -1.060).
- Bonferroni threshold for 187 two-sided tests: |t| ≈ 3.65.

The table is sorted by pooled selection performance. A positive cell is not a discovery; the holdout and the placebo/reversal checks decide whether it is worth a forward ledger.
