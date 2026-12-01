# SEC 13F institutional ownership-change screen

Protocol `sec-13f-institutional-ownership-change-v1`; 100 100-name and 100 200-name folds; 433,983 aggregated 13F issuer-report records; 174 trials logged.
As-filed original 13F-HR submissions only (amendments excluded); filings are used strictly after filing date. A 45-day report-period lag is required. Issuer names are normalized to the SEC ticker/CIK list; unmatched names are omitted.
Signals are changes in reported institutional positions, not analyst recommendations. Dollar-flow change is adjusted for issuer price return; costs are 10/25 bps.

| Cohort | Split | Signal | Folds | Candidate CAGR | Sharpe | Δ vs momentum/mo (95% CI) | p+ |
|---|---|---|---:|---:|---:|---:|---:|
| 100 names | development | Price-adjusted institutional-value flow | 43 | +17.80% | +0.77 | +0.27% ([-0.69%, +1.08%]) | 0.329 |
| 100 names | validation | Price-adjusted institutional-value flow | 24 | -0.22% | +0.10 | -0.42% ([-1.10%, +0.29%]) | 0.671 |
| 100 names | holdout | Price-adjusted institutional-value flow | 33 | +30.59% | +1.49 | -0.30% ([-1.90%, +1.08%]) | 0.638 |
| 100 names | all | Price-adjusted institutional-value flow | 100 | +17.14% | +0.81 | -0.08% ([-0.83%, +0.55%]) | 0.574 |
| 100 names | development | Change in reporting-manager breadth | 43 | +22.11% | +0.98 | +0.53% ([-0.72%, +1.51%]) | 0.130 |
| 100 names | validation | Change in reporting-manager breadth | 24 | -2.20% | +0.01 | -0.59% ([-1.42%, +0.35%]) | 0.757 |
| 100 names | holdout | Change in reporting-manager breadth | 33 | +37.38% | +1.40 | +0.23% ([-1.13%, +1.37%]) | 0.360 |
| 100 names | all | Change in reporting-manager breadth | 100 | +20.39% | +0.90 | +0.16% ([-0.58%, +0.85%]) | 0.320 |
| 200 names | development | Price-adjusted institutional-value flow | 43 | +16.30% | +0.66 | +0.12% ([-0.86%, +1.03%]) | 0.441 |
| 200 names | validation | Price-adjusted institutional-value flow | 24 | -2.66% | +0.01 | -0.41% ([-1.27%, +0.58%]) | 0.652 |
| 200 names | holdout | Price-adjusted institutional-value flow | 33 | +26.22% | +1.26 | -0.63% ([-2.32%, +0.79%]) | 0.756 |
| 200 names | all | Price-adjusted institutional-value flow | 100 | +14.51% | +0.66 | -0.26% ([-0.97%, +0.43%]) | 0.692 |
| 200 names | development | Change in reporting-manager breadth | 43 | +20.74% | +0.90 | +0.31% ([-0.88%, +1.35%]) | 0.294 |
| 200 names | validation | Change in reporting-manager breadth | 24 | -5.00% | -0.06 | -0.56% ([-1.47%, +0.30%]) | 0.742 |
| 200 names | holdout | Change in reporting-manager breadth | 33 | +35.94% | +1.46 | +0.04% ([-1.26%, +1.36%]) | 0.478 |
| 200 names | all | Change in reporting-manager breadth | 100 | +18.56% | +0.82 | +0.02% ([-0.67%, +0.69%]) | 0.484 |

## Limits

13F captures long institutional holdings, is filed with a delay, and omits short positions. Name mapping and late-report coverage can be incomplete. This is an exploratory screen on previously inspected return dates; holdout-only performance is not promotable.

Generated files: `data/demo/institutional_13f_v1.json`, `data/demo/institutional_13f_v1.md`.
