# SEC filing-date earnings drift proxy

Protocol `sec-post-filing-drift-proxy-v1`; 121 matched 100-name folds; 143 200-name folds; 169 logged trials.
An event is used only after its 10-Q/10-K filing date and after the next trading session's market-adjusted return is observed. Same-day data are excluded. Signal combines standardized year-over-year net-income-margin change with the first post-filing stock return relative to SPY.
Top 20 equal-weight, next 21-session return, costs 10/25 bps. Matched momentum uses the same eligible names and dates.

| Cohort | Split | Signal | Folds | Candidate CAGR | Sharpe | Δ vs momentum/mo (95% CI) | p+ |
|---|---|---|---:|---:|---:|---:|---:|
| 100 names | development | Standardized quarterly earnings-change proxy | 84 | +11.60% | +0.71 | -0.15% ([-0.58%, +0.30%]) | 0.713 |
| 100 names | development | Post-filing market-adjusted reaction | 84 | +13.62% | +0.84 | -0.01% ([-0.36%, +0.34%]) | 0.513 |
| 100 names | development | Equal-rank earnings × reaction | 84 | +13.19% | +0.82 | -0.04% ([-0.42%, +0.31%]) | 0.571 |
| 100 names | validation | Standardized quarterly earnings-change proxy | 18 | +0.29% | +0.11 | -1.23% ([-2.11%, -0.30%]) | 0.990 |
| 100 names | validation | Post-filing market-adjusted reaction | 18 | +0.11% | +0.11 | -1.23% ([-2.22%, -0.31%]) | 0.996 |
| 100 names | validation | Equal-rank earnings × reaction | 18 | -1.31% | +0.04 | -1.35% ([-2.44%, -0.17%]) | 0.989 |
| 100 names | holdout | Standardized quarterly earnings-change proxy | 19 | +47.94% | +3.55 | -0.15% ([-0.97%, +0.73%]) | 0.614 |
| 100 names | holdout | Post-filing market-adjusted reaction | 19 | +33.39% | +3.02 | -1.05% ([-1.79%, -0.26%]) | 0.976 |
| 100 names | holdout | Equal-rank earnings × reaction | 19 | +42.42% | +3.39 | -0.49% ([-1.34%, +0.52%]) | 0.809 |
| 100 names | all | Standardized quarterly earnings-change proxy | 121 | +14.80% | +0.88 | -0.31% ([-0.68%, +0.08%]) | 0.925 |
| 100 names | all | Post-filing market-adjusted reaction | 121 | +14.33% | +0.88 | -0.35% ([-0.71%, +0.00%]) | 0.953 |
| 100 names | all | Equal-rank earnings × reaction | 121 | +14.97% | +0.91 | -0.31% ([-0.69%, +0.06%]) | 0.931 |
| 200 names | development | Standardized quarterly earnings-change proxy | 89 | +14.64% | +0.83 | -0.06% ([-0.50%, +0.44%]) | 0.577 |
| 200 names | development | Post-filing market-adjusted reaction | 89 | +16.53% | +0.96 | +0.06% ([-0.39%, +0.50%]) | 0.425 |
| 200 names | development | Equal-rank earnings × reaction | 89 | +16.56% | +1.04 | +0.04% ([-0.41%, +0.51%]) | 0.445 |
| 200 names | validation | Standardized quarterly earnings-change proxy | 22 | +2.00% | +0.20 | -0.73% ([-1.23%, -0.22%]) | 0.915 |
| 200 names | validation | Post-filing market-adjusted reaction | 22 | +3.33% | +0.26 | -0.63% ([-1.37%, -0.05%]) | 0.898 |
| 200 names | validation | Equal-rank earnings × reaction | 22 | -0.30% | +0.08 | -0.92% ([-1.56%, -0.24%]) | 0.941 |
| 200 names | holdout | Standardized quarterly earnings-change proxy | 32 | +23.41% | +1.31 | -0.18% ([-1.08%, +0.58%]) | 0.644 |
| 200 names | holdout | Post-filing market-adjusted reaction | 32 | +15.46% | +1.05 | -0.77% ([-1.53%, -0.02%]) | 0.962 |
| 200 names | holdout | Equal-rank earnings × reaction | 32 | +21.15% | +1.17 | -0.33% ([-0.99%, +0.30%]) | 0.763 |
| 200 names | all | Standardized quarterly earnings-change proxy | 143 | +14.46% | +0.83 | -0.19% ([-0.58%, +0.22%]) | 0.789 |
| 200 names | all | Post-filing market-adjusted reaction | 143 | +14.15% | +0.86 | -0.23% ([-0.62%, +0.14%]) | 0.849 |
| 200 names | all | Equal-rank earnings × reaction | 143 | +14.77% | +0.90 | -0.19% ([-0.56%, +0.20%]) | 0.816 |

## Limits

This is a filing-based proxy, not consensus earnings surprise. It is a fixed exploratory test on previously inspected dates. Any development/validation survivor still requires a new prospective ledger; holdout-only gains do not count.

Generated files: `data/demo/sec_pead_v1.json`, `data/demo/sec_pead_v1.md`.
