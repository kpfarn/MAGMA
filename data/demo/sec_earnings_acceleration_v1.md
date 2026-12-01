# SEC annual earnings-acceleration screen

Protocol `sec-filed-annual-acceleration-v1`; cached SEC annual filings; 226 companies available; 157 historical trials logged.
Signals are selected only from filings with `filed < signal date`; same-day filings are excluded. Annual filings older than 550 days and amended/future filings not yet available are excluded.
This is not analyst-consensus earnings surprise: these are filing-dated changes in reported metrics.
Each signal is ranked only among names with that feature; the matched momentum control uses the exact same names and dates.
Costs: 10 and 25 bps per dollar of long-side turnover; equal-weight top 20; paired six-fold block bootstrap.

## Matched returns

| Signal | Split | Folds | Median coverage | Candidate CAGR | Sharpe | Max DD | vs matched momentum/mo (95% CI) | p+ |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Revenue-growth acceleration | development | 89 | 91 | +12.80% | +0.72 | -22.87% | -0.14% ([-0.77%, +0.52%]) | 0.661 |
| Revenue-growth acceleration | validation | 24 | 94 | +0.39% | +0.13 | -23.15% | -0.28% ([-1.62%, +1.03%]) | 0.623 |
| Revenue-growth acceleration | holdout | 33 | 94 | +38.79% | +1.94 | -7.85% | +0.13% ([-1.04%, +1.25%]) | 0.439 |
| Revenue-growth acceleration | all | 146 | 93 | +15.98% | +0.85 | -23.08% | -0.10% ([-0.61%, +0.42%]) | 0.628 |
| Operating-margin improvement | development | 89 | 71 | +19.05% | +0.98 | -22.28% | +0.25% ([-0.42%, +0.93%]) | 0.217 |
| Operating-margin improvement | validation | 24 | 75 | -4.15% | -0.04 | -32.82% | -0.07% ([-1.07%, +0.70%]) | 0.537 |
| Operating-margin improvement | holdout | 33 | 75 | +31.95% | +1.41 | -11.83% | -0.48% ([-2.35%, +1.13%]) | 0.727 |
| Operating-margin improvement | all | 146 | 74 | +17.60% | +0.87 | -32.77% | +0.03% ([-0.58%, +0.59%]) | 0.457 |
| Earnings/assets improvement | development | 89 | 88 | +14.91% | +0.87 | -19.14% | -0.01% ([-0.64%, +0.67%]) | 0.518 |
| Earnings/assets improvement | validation | 24 | 92 | -6.12% | -0.15 | -31.64% | -0.87% ([-1.67%, -0.13%]) | 0.855 |
| Earnings/assets improvement | holdout | 33 | 93 | +38.25% | +1.69 | -11.49% | +0.13% ([-1.00%, +1.27%]) | 0.425 |
| Earnings/assets improvement | all | 146 | 91 | +15.91% | +0.85 | -31.58% | -0.12% ([-0.59%, +0.39%]) | 0.664 |

## Readout

Historical results are exploratory: prior project work has inspected the shared dates, the candidate family is now logged, and a positive retrospective result would require a new locked prospective test. Do not promote a signal from holdout-only performance or choose among these metrics after seeing the table.

For a genuine consensus surprise/revision signal, point-in-time analyst estimates are needed. This repository does not currently contain that history; substituting present-day estimates would leak future information.

Generated files: `data/demo/sec_earnings_acceleration_v1.json`, `data/demo/sec_earnings_acceleration_v1.md`.
