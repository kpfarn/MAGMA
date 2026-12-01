# SEC quarterly earnings-surprise proxy screen

Protocol `sec-quarterly-earnings-surprise-proxy-v2`; 221 companies with quarterly facts; 163 historical trials logged.
Only direct 60–130 day XBRL flows filed strictly before the signal date are used. Same-day filings, YTD-derived quarters, and quarter 4 estimates are excluded. Latest filing older than 220 days is missing.
The earnings feature is a standardized year-over-year net-income-margin change, not analyst consensus.
Momentum is compared on exactly the same names and dates; top 20 equal weight; costs 10/25 bps.

| Signal | Split | Folds | Median names | Candidate CAGR | Sharpe | Δ vs momentum/mo (95% CI) | p+ |
|---|---|---:|---:|---:|---:|---:|---:|
| Standardized quarterly earnings-margin surprise proxy | development | 89 | 87 | +16.58% | +0.99 | +0.08% ([-0.39%, +0.57%]) | 0.395 |
| Standardized quarterly earnings-margin surprise proxy | validation | 24 | 92 | -5.99% | -0.25 | -0.96% ([-1.93%, -0.13%]) | 0.928 |
| Standardized quarterly earnings-margin surprise proxy | holdout | 33 | 91 | +22.29% | +1.21 | -0.46% ([-1.67%, +0.72%]) | 0.767 |
| Standardized quarterly earnings-margin surprise proxy | all | 146 | 90 | +13.77% | +0.83 | -0.21% ([-0.66%, +0.22%]) | 0.796 |
| Quarterly revenue-growth acceleration | development | 89 | 88 | +16.78% | +0.97 | +0.11% ([-0.42%, +0.67%]) | 0.366 |
| Quarterly revenue-growth acceleration | validation | 24 | 92 | -7.05% | -0.29 | -1.05% ([-2.08%, -0.11%]) | 0.890 |
| Quarterly revenue-growth acceleration | holdout | 33 | 92 | +31.45% | +1.57 | -0.30% ([-2.23%, +1.58%]) | 0.627 |
| Quarterly revenue-growth acceleration | all | 146 | 91 | +15.54% | +0.88 | -0.17% ([-0.77%, +0.41%]) | 0.708 |
| Quarterly operating-margin change | development | 89 | 67 | +18.75% | +1.00 | +0.25% ([-0.29%, +0.78%]) | 0.212 |
| Quarterly operating-margin change | validation | 24 | 74 | -8.19% | -0.27 | -0.42% ([-1.53%, +0.83%]) | 0.726 |
| Quarterly operating-margin change | holdout | 33 | 74 | +46.29% | +1.68 | +0.39% ([-0.50%, +1.35%]) | 0.242 |
| Quarterly operating-margin change | all | 146 | 72 | +19.35% | +0.94 | +0.17% ([-0.27%, +0.62%]) | 0.248 |

## Interpretation limits

These shared historical dates have been inspected in prior project work. This is an exploratory rejection screen; no holdout-only winner is promotable. Any positive development/validation result would require a separately frozen prospective test.

The repository has no historical analyst estimate/revision data. These filing-based features are proxies, not consensus earnings surprises.

Generated files: `data/demo/sec_quarterly_earnings_v2.json`, `data/demo/sec_quarterly_earnings_v2.md`.
