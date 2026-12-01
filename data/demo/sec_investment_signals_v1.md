# SEC conservative-investment factor screen

Protocol `sec-conservative-investment-accruals-v1`; 226 SEC companies; 167 trials logged.
Asset growth is the negative year-over-year asset change; low accruals is operating cash flow minus net income over average assets. Both use only filings dated strictly before signal day; latest filing age is capped at 550 days.
Equal-weight top 20; compare with 6–1 momentum on exactly the same names/dates; 10/25 bps turnover costs.

## 100-name cohort

| Signal | Split | Folds | Median names | CAGR | Sharpe | Δ vs momentum/mo (95% CI) | p+ |
|---|---|---:|---:|---:|---:|---:|---:|
| Conservative asset growth | development | 89 | 91 | +15.19% | +0.93 | +0.00% ([-0.54%, +0.53%]) | 0.495 |
| Conservative asset growth | validation | 24 | 94 | +10.11% | +0.69 | +0.38% ([-1.18%, +1.91%]) | 0.322 |
| Conservative asset growth | holdout | 33 | 94 | +28.27% | +2.04 | -0.61% ([-2.06%, +0.79%]) | 0.724 |
| Conservative asset growth | all | 146 | 93 | +17.17% | +1.09 | -0.07% ([-0.58%, +0.45%]) | 0.582 |
| Low accruals / high cash conversion | development | 89 | 68 | +16.89% | +0.88 | +0.16% ([-0.43%, +0.79%]) | 0.295 |
| Low accruals / high cash conversion | validation | 24 | 88 | +4.50% | +0.30 | +0.02% ([-0.95%, +0.91%]) | 0.489 |
| Low accruals / high cash conversion | holdout | 33 | 91 | +26.87% | +1.44 | -0.69% ([-2.76%, +0.98%]) | 0.768 |
| Low accruals / high cash conversion | all | 146 | 87 | +16.92% | +0.89 | -0.05% ([-0.74%, +0.54%]) | 0.569 |
## 200-name cohort

| Signal | Split | Folds | Median names | CAGR | Sharpe | Δ vs momentum/mo (95% CI) | p+ |
|---|---|---:|---:|---:|---:|---:|---:|
| Conservative asset growth | development | 89 | 143 | +18.24% | +0.98 | -0.19% ([-0.64%, +0.31%]) | 0.686 |
| Conservative asset growth | validation | 24 | 152 | +12.08% | +0.84 | +0.33% ([-1.37%, +2.07%]) | 0.368 |
| Conservative asset growth | holdout | 33 | 157 | +23.39% | +1.64 | -0.61% ([-2.17%, +1.06%]) | 0.719 |
| Conservative asset growth | all | 146 | 151 | +18.36% | +1.07 | -0.20% ([-0.76%, +0.41%]) | 0.704 |
| Low accruals / high cash conversion | development | 89 | 113 | +18.23% | +0.85 | +0.04% ([-0.54%, +0.67%]) | 0.461 |
| Low accruals / high cash conversion | validation | 24 | 145 | +8.27% | +0.45 | +0.33% ([-0.58%, +1.70%]) | 0.370 |
| Low accruals / high cash conversion | holdout | 33 | 153 | +32.98% | +1.78 | +0.11% ([-2.02%, +1.90%]) | 0.462 |
| Low accruals / high cash conversion | all | 146 | 142 | +19.69% | +0.94 | +0.10% ([-0.52%, +0.74%]) | 0.392 |

## Limits

Exploratory historical screen on previously inspected dates. A holdout-only result is not promotable; a development/validation survivor needs a separately frozen prospective test.

Generated files: `data/demo/sec_investment_signals_v1.json`, `data/demo/sec_investment_signals_v1.md`.
