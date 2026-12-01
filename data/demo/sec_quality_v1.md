# SEC filing-quality stock selection

Protocol `sec-filed-annual-quality-v1`; 128 folds (2016-02-02 → 2026-09-11), 226 SEC company records.
Each annual fundamental is used only after its SEC `filed` date; filings older than 550 days are treated as missing. Missing company data receives a neutral quality score.

Quality is the equal-weight cross-sectional z-score of ROA, operating margin, operating cash flow/assets, gross profit/assets, and annual revenue growth. The blended rank is a fixed 50/50 blend of standardized 126-day momentum and quality.

## Matched results

| Split | Coverage | Quality+momentum vs momentum/mo | 95% CI | p+ | Quality-only vs momentum/mo |
|---|---:|---:|---:|---:|---:|
| development | 92.5% (92/100 median) | +0.18% | [-0.14%, +0.49%] | 0.142 | +0.30% (p+ 0.174) |
| validation | 93.8% (94/100 median) | -0.25% | [-0.64%, +0.14%] | 0.905 | -0.71% (p+ 0.975) |
| holdout | 94.1% (94/100 median) | -0.02% | [-0.42%, +0.41%] | 0.529 | -0.40% (p+ 0.736) |
| all | 93.1% (94/100 median) | +0.05% | [-0.16%, +0.26%] | 0.346 | -0.07% (p+ 0.596) |

## Holdout portfolio diagnostics

| Model | Net CAGR | Net Sharpe | Max drawdown | Style alpha t | DSR |
|---|---:|---:|---:|---:|---:|
| Momentum baseline | +32.74% | +1.19 | -20.52% | +0.11 | 0.088 |
| SEC quality only | +29.35% | +1.55 | -13.44% | +0.24 | 0.130 |
| 50/50 quality + momentum | +32.96% | +1.23 | -18.01% | +0.17 | 0.091 |

Available point-in-time data covered 93.1% of names on average. See the JSON for per-date coverage and trial ledger details.

This is a retrospective factor test on a holdout inspected by earlier research. It is exploratory and not a blind validation or investment recommendation.
