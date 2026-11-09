# Head ablation — 2026-10-23

Universe: **100 names**; 41 monthly out-of-sample folds, 2023-04-20 → 2026-08-26.  
Graph: trailing 126d, `min_t=2.5`, `top_k=3`, monthly (`21` trading days).  
Prediction target: next 21 trading days simple return.  
All scores are cross-sectional percentiles; the ensemble uses the method-map weights `0.5 × resilience + 0.3 × future link + 0.2 × diffusion`.

## Return prediction

| Model | Mean IC | IC t-stat | IC hit | Top−bottom | Spread t | LS Sharpe | Top-20 excess |
|---|---:|---:|---:|---:|---:|---:|---:|
| Resilience | +0.002 | +0.07 | 51% | -0.04% | -0.06 | -0.03 | -0.60% |
| Future link | +0.014 | +0.93 | 54% | +0.64% | +1.31 | +0.71 | +0.31% |
| Diffusion | +0.013 | +0.54 | 56% | +0.41% | +0.54 | +0.29 | -0.26% |
| Drop resilience | +0.018 | +1.10 | 61% | +0.79% | +1.75 | +0.94 | +0.23% |
| Drop future link | +0.008 | +0.33 | 51% | -0.16% | -0.25 | -0.14 | -0.43% |
| Drop diffusion | +0.009 | +0.41 | 49% | +0.72% | +1.12 | +0.61 | -0.03% |
| All three (0.5/0.3/0.2) | +0.012 | +0.57 | 51% | +0.20% | +0.33 | +0.18 | -0.18% |
| All three (equal) | +0.017 | +0.93 | 61% | +0.10% | +0.16 | +0.09 | -0.06% |
| Random | -0.016 | -0.99 | 49% | -0.39% | -0.78 | -0.42 | -0.35% |

## Leave-one-out contribution

| Remove | All-three IC | IC with head removed | Δ IC from head | All-three spread | Spread without head | Δ spread |
|---|---:|---:|---:|---:|---:|---:|
| Resilience | +0.012 | +0.018 | -0.006 | +0.20% | +0.79% | -0.59% |
| Future link | +0.012 | +0.008 | +0.004 | +0.20% | -0.16% | +0.36% |
| Diffusion | +0.012 | +0.009 | +0.003 | +0.20% | +0.72% | -0.52% |

LS Sharpe is the annualized mean/volatility of the monthly top-bottom spread, with no transaction costs. It is a diagnostic, not a tradable portfolio.

## Key reads

- **Drop resilience** has the best return spread (LS Sharpe +0.94, IC +0.018, t +1.10).
- Among the single heads, **Future link** has the best return spread (LS Sharpe +0.71, t +0.93); no head clears conventional significance at this sample size (max t +0.93).
- **Resilience** is not a return head (IC +0.002) but has the expected risk direction: volatility IC -0.137 (t -7.38), drawdown IC -0.095 (t -4.94).
- **Diffusion** has the strongest downside spread (+5.12%) and a negative volatility IC (-0.069), so it looks more like a downside/risk head than a pure return head.
- The method-map **0.5 × resilience** weight is not supported for return prediction: all-three LS Sharpe is +0.18 versus +0.94 when resilience is dropped. Keep resilience as an overlay until it earns return weight.
- The three head scores are nearly uncorrelated (max |pairwise rank correlation| 0.03), so an ensemble has diversification potential even though the individual return signals are weak.

## Risk prediction

| Model | Volatility IC | Vol t | Drawdown IC | DD t | Downside spread | Downside t |
|---|---:|---:|---:|---:|---:|---:|
| Resilience | -0.137 | -7.38 | -0.095 | -4.94 | +1.59% | +0.62 |
| Future link | +0.024 | +1.40 | +0.005 | +0.28 | +2.68% | +1.17 |
| Diffusion | -0.069 | -2.04 | -0.041 | -1.54 | +5.12% | +1.57 |
| Drop resilience | -0.016 | -0.77 | -0.018 | -0.88 | +2.80% | +1.06 |
| Drop future link | -0.148 | -6.74 | -0.103 | -5.09 | +3.41% | +1.16 |
| Drop diffusion | -0.099 | -4.85 | -0.076 | -3.83 | +3.05% | +1.10 |
| All three (0.5/0.3/0.2) | -0.115 | -5.18 | -0.083 | -4.17 | +4.02% | +1.48 |
| All three (equal) | -0.097 | -3.88 | -0.072 | -3.49 | +3.05% | +1.07 |
| Random | +0.008 | +0.59 | +0.014 | +0.92 | +0.61% | +0.26 |

Volatility IC is `Spearman(score, next-21d realized volatility)`: negative is good for a risk score. Drawdown IC is `Spearman(score, −max drawdown)`: negative means higher score → smaller drawdown. Downside spread is bottom-20 negative-return rate minus top-20 rate: positive means the top bucket had fewer down months.

## Head correlations

Average cross-sectional rank correlation across evaluation dates:

| | Resilience | Future link | Diffusion |
|---|---:|---:|---:|
| **Resilience** | +1.00 | +0.03 | +0.01 |
| **Future link** | +0.03 | +1.00 | -0.01 |
| **Diffusion** | +0.01 | -0.01 | +1.00 |

## Caveat

First joint head screen on the 100-name current-liquidity demo. Only 3.5 years of monthly folds, overlapping graph windows, and a current-universe selection bias. No multiple-testing correction; the long-short spread is a diagnostic with no transaction costs. The heads are graph proxies, not validated return forecasts; do not treat this as a buy list.
