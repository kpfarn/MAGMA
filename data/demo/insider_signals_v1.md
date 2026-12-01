# SEC insider-purchase signal screen

Protocol `sec-insider-open-market-flow-v1`; 146 100-name and 146 200-name PIT folds; 191664 filtered open-market transactions; 172 trials logged.
Source is the SEC's quarterly as-filed Insider Transactions Data Sets (Form 4). Only non-derivative common-stock transaction codes P/S are included. Filings are available strictly after filing date; lookback is 180 calendar days. Transactions flagged as 10b5-1 are excluded where the data set supplies that flag; older blank flags remain unknown.
Insider dollar flow is divided by 63-day average dollar volume from adjusted close × reported volume. Momentum breaks ties for equal insider scores; costs 10/25 bps. Volume split-adjustment remains a known proxy limitation.

| Cohort | Split | Signal | Folds | Candidate CAGR | Sharpe | Δ vs momentum/mo (95% CI) | p+ |
|---|---|---|---:|---:|---:|---:|---:|
| 100 names | development | Open-market buys / 63-day dollar volume | 89 | +16.56% | +0.83 | +0.23% ([-0.34%, +0.85%]) | 0.291 |
| 100 names | validation | Open-market buys / 63-day dollar volume | 24 | +0.07% | +0.11 | -0.42% ([-1.73%, +0.96%]) | 0.674 |
| 100 names | holdout | Open-market buys / 63-day dollar volume | 33 | +22.31% | +1.11 | -0.84% ([-2.78%, +0.73%]) | 0.792 |
| 100 names | all | Open-market buys / 63-day dollar volume | 146 | +14.93% | +0.77 | -0.12% ([-0.78%, +0.45%]) | 0.624 |
| 100 names | development | Net buys less sells / 63-day dollar volume | 89 | +12.25% | +0.63 | -0.07% ([-0.68%, +0.46%]) | 0.561 |
| 100 names | validation | Net buys less sells / 63-day dollar volume | 24 | +9.79% | +0.60 | +0.31% ([-1.32%, +1.60%]) | 0.367 |
| 100 names | holdout | Net buys less sells / 63-day dollar volume | 33 | +16.08% | +0.98 | -1.33% ([-3.47%, +0.18%]) | 0.917 |
| 100 names | all | Net buys less sells / 63-day dollar volume | 146 | +12.71% | +0.69 | -0.29% ([-0.94%, +0.33%]) | 0.780 |
| 100 names | development | Net buy/sell filing count | 89 | +11.04% | +0.58 | -0.15% ([-0.84%, +0.48%]) | 0.626 |
| 100 names | validation | Net buy/sell filing count | 24 | +10.31% | +0.62 | +0.35% ([-1.06%, +1.80%]) | 0.347 |
| 100 names | holdout | Net buy/sell filing count | 33 | +17.42% | +1.01 | -1.23% ([-2.87%, +0.05%]) | 0.928 |
| 100 names | all | Net buy/sell filing count | 146 | +12.34% | +0.66 | -0.31% ([-0.97%, +0.31%]) | 0.799 |
| 200 names | development | Open-market buys / 63-day dollar volume | 89 | +15.87% | +0.75 | -0.02% ([-0.70%, +0.61%]) | 0.516 |
| 200 names | validation | Open-market buys / 63-day dollar volume | 24 | +10.29% | +0.56 | +0.58% ([-0.72%, +1.93%]) | 0.265 |
| 200 names | holdout | Open-market buys / 63-day dollar volume | 33 | +12.52% | +0.97 | -1.70% ([-4.26%, +0.44%]) | 0.886 |
| 200 names | all | Open-market buys / 63-day dollar volume | 146 | +14.19% | +0.74 | -0.30% ([-1.11%, +0.43%]) | 0.740 |
| 200 names | development | Net buys less sells / 63-day dollar volume | 89 | +15.38% | +0.72 | -0.04% ([-0.64%, +0.48%]) | 0.538 |
| 200 names | validation | Net buys less sells / 63-day dollar volume | 24 | +1.85% | +0.19 | -0.08% ([-1.40%, +0.93%]) | 0.538 |
| 200 names | holdout | Net buys less sells / 63-day dollar volume | 33 | +17.98% | +1.12 | -1.26% ([-3.43%, +0.36%]) | 0.866 |
| 200 names | all | Net buys less sells / 63-day dollar volume | 146 | +13.62% | +0.69 | -0.33% ([-1.00%, +0.26%]) | 0.789 |
| 200 names | development | Net buy/sell filing count | 89 | +11.98% | +0.59 | -0.29% ([-0.96%, +0.28%]) | 0.739 |
| 200 names | validation | Net buy/sell filing count | 24 | -1.22% | +0.05 | -0.33% ([-1.22%, +0.56%]) | 0.662 |
| 200 names | holdout | Net buy/sell filing count | 33 | +20.81% | +1.20 | -1.05% ([-2.85%, +0.30%]) | 0.860 |
| 200 names | all | Net buy/sell filing count | 146 | +11.60% | +0.61 | -0.47% ([-1.08%, +0.06%]) | 0.895 |

## Limits

This is exploratory and uses historical dates previously inspected by other project work. A signal must improve in development and validation and survive the wider cohort before a new prospective ledger is warranted. These are insider-flow predictors, not analyst revisions.

Generated files: `data/demo/insider_signals_v1.json`, `data/demo/insider_signals_v1.md`.
