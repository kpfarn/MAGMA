# Robustness lab — independent OOS and improvement tests

Protocol `robustness-lab-v1` · generated 2026-11-29T23:14:06+00:00 · data through 2026-10-02.

The default method is unchanged. Every row is a test.

## Independent ETF sleeve switch

| Variant | Final $10k | Sharpe | Avg maxDD |
|---|---:|---:|---:|
| momentum vs value ETF: switch | $124,083 | 1.36 | -19.5% |
| momentum vs value ETF: MTUM | $40,706 | 0.78 | -28.3% |
| momentum vs value ETF: VLUE | $33,535 | 0.68 | -25.5% |
| SPY | $37,707 | 0.86 | -23.0% |
| momentum vs quality ETF: switch | $91,180 | 1.27 | -22.4% |
| momentum vs quality ETF: MTUM | $40,706 | 0.78 | -28.3% |
| momentum vs quality ETF: QUAL | $35,774 | 0.83 | -24.4% |
| SPY | $37,707 | 0.86 | -23.0% |
| momentum vs low-vol ETF: switch | $98,669 | 1.41 | -20.3% |
| momentum vs low-vol ETF: MTUM | $40,706 | 0.78 | -28.3% |
| momentum vs low-vol ETF: USMV | $28,603 | 0.85 | -20.1% |
| SPY | $37,707 | 0.86 | -23.0% |

## Long-history sector proxy (1999+)

| Variant | Final $10k | Sharpe | Avg maxDD |
|---|---:|---:|---:|
| sector proxy: switch | $67,468 | 0.62 | -34.8% |
| sector proxy: momentum | $80,010 | 0.60 | -43.8% |
| sector proxy: defensive | $82,436 | 0.72 | -32.8% |
| sector proxy: SPY | $79,114 | 0.57 | -51.2% |

The sector proxy is a **negative control**: the switch does not beat always-defensive or always-momentum over 1999–2026. The effect is not universal across implementations.

## Cohort sensitivity: top-100 vs top-200 universe

| Universe | Switch | Final | SPY |
|---|---:|---:|---:|
| top 100 | $74,714 | $48,299 | $37,831 |
| top 200 | $106,475 | $71,156 | $37,831 |

The top-100 cohort is weaker but still positive and still beats the method baseline and SPY. It is a cohort-sensitivity check, not an independent time sample.

## ETF multi-sleeve test (2013–2026)

| Set | Lookback | Switch final | Switch Sharpe | Equal-weight final | Equal Sharpe |
|---|---:|---:|---:|---:|---:|
| 2-sleeve MTUM/VLUE | 1 | $150,470 | 1.49 | $37,740 | 0.79 |
| 2-sleeve MTUM/VLUE | 2 | $122,988 | 1.36 | $37,740 | 0.79 |
| 2-sleeve MTUM/VLUE | 3 | $99,194 | 1.23 | $37,740 | 0.79 |
| 2-sleeve MTUM/VLUE | 4 | $76,114 | 1.07 | $37,740 | 0.79 |
| 2-sleeve MTUM/VLUE | 6 | $60,969 | 0.98 | $37,740 | 0.79 |
| 3-sleeve + QUAL | 1 | $189,189 | 1.63 | $37,244 | 0.82 |
| 3-sleeve + QUAL | 2 | $161,109 | 1.54 | $37,244 | 0.82 |
| 3-sleeve + QUAL | 3 | $120,955 | 1.37 | $37,244 | 0.82 |
| 3-sleeve + QUAL | 4 | $96,781 | 1.25 | $37,244 | 0.82 |
| 3-sleeve + QUAL | 6 | $78,762 | 1.12 | $37,244 | 0.82 |
| 4-sleeve + USMV | 1 | $253,964 | 1.88 | $35,076 | 0.85 |
| 4-sleeve + USMV | 2 | $207,485 | 1.74 | $35,076 | 0.85 |
| 4-sleeve + USMV | 3 | $156,365 | 1.58 | $35,076 | 0.85 |
| 4-sleeve + USMV | 4 | $123,361 | 1.44 | $35,076 | 0.85 |
| 4-sleeve + USMV | 6 | $93,566 | 1.26 | $35,076 | 0.85 |

The ETF multi-sleeve winner is strong over 2013–2026, but this is still a short, single-regime sample.

## Long-history FF factor multi-sleeve test (1963–2026)

Monthly long-short factor sleeves. This is a mechanism test, not an investable long-only portfolio.

| Set | Lookback | Switch CAGR | Switch Sharpe | Switch DD | Equal CAGR | Equal Sharpe | Equal DD |
|---|---:|---:|---:|---:|---:|---:|---:|
| 3-sleeve MKT/HML/MOM | 1 | +9.0% | 0.71 | -41.7% | +6.1% | 1.00 | -24.1% |
| 3-sleeve MKT/HML/MOM | 2 | +5.9% | 0.48 | -42.7% | +6.1% | 1.00 | -24.1% |
| 3-sleeve MKT/HML/MOM | 3 | +9.5% | 0.73 | -32.6% | +6.1% | 1.00 | -24.1% |
| 3-sleeve MKT/HML/MOM | 6 | +6.4% | 0.50 | -58.5% | +6.1% | 1.00 | -24.1% |
| 3-sleeve MKT/HML/MOM | 12 | +6.8% | 0.52 | -40.5% | +6.1% | 1.00 | -24.1% |
| 4-sleeve MKT/HML/RMW/MOM | 1 | +9.0% | 0.72 | -31.5% | +5.4% | 1.09 | -16.8% |
| 4-sleeve MKT/HML/RMW/MOM | 2 | +6.8% | 0.57 | -35.4% | +5.4% | 1.09 | -16.8% |
| 4-sleeve MKT/HML/RMW/MOM | 3 | +8.3% | 0.67 | -34.5% | +5.4% | 1.09 | -16.8% |
| 4-sleeve MKT/HML/RMW/MOM | 6 | +7.6% | 0.61 | -52.7% | +5.4% | 1.09 | -16.8% |
| 4-sleeve MKT/HML/RMW/MOM | 12 | +8.0% | 0.63 | -26.6% | +5.4% | 1.09 | -16.8% |
| 5-sleeve + CMA | 1 | +8.7% | 0.73 | -31.5% | +5.0% | 1.14 | -13.7% |
| 5-sleeve + CMA | 2 | +7.1% | 0.60 | -33.9% | +5.0% | 1.14 | -13.7% |
| 5-sleeve + CMA | 3 | +8.1% | 0.66 | -34.2% | +5.0% | 1.14 | -13.7% |
| 5-sleeve + CMA | 6 | +7.6% | 0.61 | -54.2% | +5.0% | 1.14 | -13.7% |
| 5-sleeve + CMA | 12 | +7.9% | 0.62 | -26.4% | +5.0% | 1.14 | -13.7% |

This is the key overfitting check: over 1963–2026 the 3/4/5-sleeve winner raises CAGR but **loses to equal-weight on Sharpe and drawdown** in every set. The 2014–2026 stock multi-sleeve result does not generalize.

## Fama-French 5 + momentum

OLS on 21-session switch returns; n=608, R²=0.64.

| Term | Beta | t |
|---|---:|---:|
| alpha | +0.009 | +4.41 |
| market | +1.103 | +18.55 |
| size | -0.093 | -1.11 |
| value | +0.323 | +3.21 |
| profitability | -0.083 | -0.76 |
| investment | -0.027 | -0.19 |
| momentum | -0.115 | -1.14 |

Annualized alpha: **+9.3%**.

## Reality check and bootstrap

Max-statistic reality check across 96 variants: observed +0.35% per 21d, p = **0.552**, 95th percentile +0.56%.

Switch minus method baseline: mean +0.35% per 21d, 95% CI +0.14% to +0.58%.

The bootstrap says the return-max switch's **mean** excess over the method baseline is positive. The reality check says the **best-of-96** claim is not significant under a max-statistic test. Both are true: the average effect is positive, but the search over variants is fragile.

## Cost and regime stress

| Cost | Final $10k | Sharpe | Avg maxDD |
|---|---:|---:|---:|
| 20bps | $106,475 | 1.06 | -26.3% |
| 50bps | $74,118 | 0.91 | -26.8% |
| 100bps | $40,428 | 0.66 | -28.3% |

| Regime | Switch | Final | SPY |
|---|---:|---:|---:|
| 2014-2019 | $24,362 | $19,163 | $16,674 |
| 2020 | $12,617 | $12,904 | $11,534 |
| 2021-2023 | $17,525 | $14,897 | $12,642 |
| 2024-2026 | $20,452 | $19,539 | $15,532 |

## Improvement candidates (tested only)

| Candidate | Final $10k | Sharpe | Avg maxDD |
|---|---:|---:|---:|
| 4-sleeve: + quality | $257,959 | 1.46 | -24.5% |
| 3-sleeve: peer / momentum / low-vol | $174,294 | 1.32 | -24.3% |
| vol target 21% cap 1.5 | $158,402 | 1.17 | -27.4% |
| vol target 18% cap 1.5 | $136,684 | 1.18 | -25.3% |
| Return-max switch | $106,475 | 1.06 | -26.3% |
| margin 0.5% | $105,982 | 1.05 | -26.8% |
| continuous weights (2% scale) | $104,824 | 1.06 | -26.4% |
| margin 1.0% | $104,640 | 1.05 | -26.8% |
| ensemble lookbacks 1-4 | $97,710 | 1.03 | -26.3% |
| margin 2.0% | $97,265 | 1.01 | -27.3% |
| ensemble lookbacks 1-6 | $87,465 | 0.97 | -26.3% |
| vol target 18% cap 1.0 | $79,553 | 1.16 | -20.3% |
| beta hedge 50% | $51,046 | 0.94 | -20.6% |
| beta hedge 100% | $22,913 | 0.55 | -24.9% |

The 3-sleeve and 4-sleeve stock results are still large in-sample after fixing the lookahead bug (the first pass accidentally used the current 21-session return in the trailing mean). The long-history FF factor test shows why they should not be promoted: over 1963–2026 the winner rule loses to equal-weight on Sharpe and drawdown. They are tests only.

## Read

The ETF implementation is strongly positive ($124,083 on $10k); the top-100 cohort is $74,714 vs $48,299 for the method baseline; the long-history sector proxy is a negative control: $67,468 versus $80,010 for always-momentum and $82,436 for always-defensive. The effect is not universal. The canonical FF5+momentum alpha is +9.3%/yr (alpha t +4.41). The return-max switch's mean excess over the method baseline is +0.35% per 21d (95% CI +0.14% to +0.58%), but the max-statistic reality check across 96 variants has p=0.552; the best-of-search claim is fragile. Costs are decisive: 50 bps leaves $74,118, 100 bps leaves $40,428. The 3- and 4-sleeve stock improvements were initially inflated by a lookahead bug; corrected they are still large in-sample, but the 1963–2026 FF factor test shows the winner rule loses to equal-weight on Sharpe and drawdown. They are overfit tests, not promotions. The default method is unchanged.

## Caveats

- The ETF/sector tests are independent proxies, not the stock implementation.
- The sector proxy uses a different universe and should not be read as a direct OOS result.
- FF factors are canonical but the switch returns are 21-session overlapping windows.
- Improvement candidates are not promoted; the production rule is unchanged.
