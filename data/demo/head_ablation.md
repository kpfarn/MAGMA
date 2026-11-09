# Head ablation — 2026-10-23

Universe: **100 names**; 41 monthly out-of-sample folds, 2023-04-20 → 2026-08-26.  
Graph: trailing 126d, `min_t=2.5`, `top_k=3`, monthly (`21` trading days).  
Prediction target: next 21 trading days simple return.  
All scores are cross-sectional percentiles; the ensemble uses the method-map weights `0.5 × resilience + 0.3 × future link + 0.2 × diffusion`.

## Return prediction

| Model | Mean IC | IC t-stat | IC hit | Top−bottom | Spread t | LS Sharpe | Top-20 excess |
|---|---:|---:|---:|---:|---:|---:|---:|
| Resilience | -0.000 | -0.01 | 51% | -0.41% | -0.66 | -0.35 | -0.61% |
| Future link | +0.012 | +0.73 | 56% | +0.55% | +1.13 | +0.61 | +0.36% |
| Diffusion | +0.006 | +0.23 | 49% | -0.05% | -0.06 | -0.03 | -0.51% |
| Drop resilience | +0.011 | +0.70 | 54% | +0.88% | +2.14 | +1.16 | +0.35% |
| Drop future link | +0.005 | +0.25 | 54% | -0.31% | -0.46 | -0.25 | -0.51% |
| Drop diffusion | +0.008 | +0.35 | 44% | +0.06% | +0.10 | +0.05 | -0.39% |
| All three (0.5/0.3/0.2) | +0.007 | +0.34 | 44% | -0.03% | -0.05 | -0.03 | -0.39% |
| All three (equal) | +0.013 | +0.67 | 54% | -0.07% | -0.12 | -0.06 | -0.22% |
| Random | +0.019 | +1.14 | 56% | +0.64% | +1.34 | +0.73 | -0.15% |

## Leave-one-out contribution

| Remove | All-three IC | IC with head removed | Δ IC from head | All-three spread | Spread without head | Δ spread |
|---|---:|---:|---:|---:|---:|---:|
| Resilience | +0.007 | +0.011 | -0.004 | -0.03% | +0.88% | -0.91% |
| Future link | +0.007 | +0.005 | +0.002 | -0.03% | -0.31% | +0.28% |
| Diffusion | +0.007 | +0.008 | -0.001 | -0.03% | +0.06% | -0.09% |

LS Sharpe is the annualized mean/volatility of the monthly top-bottom spread, with no transaction costs. It is a diagnostic, not a tradable portfolio.

## Key reads

- **Drop resilience** has the best return spread (LS Sharpe +1.16, IC +0.011, t +0.70).
- Among the single heads, **Future link** has the best return spread (LS Sharpe +0.61, t +0.73); no head clears conventional significance at this sample size (max t +0.73).
- **Resilience** is not a return head (IC -0.000) but has the expected risk direction: volatility IC -0.140 (t -7.50), drawdown IC -0.094 (t -4.99).
- **Diffusion** has the strongest downside spread (+3.05%) and a negative volatility IC (-0.079), so it looks more like a downside/risk head than a pure return head.
- The method-map **0.5 × resilience** weight is not supported for return prediction: all-three LS Sharpe is -0.03 versus +1.16 when resilience is dropped. Keep resilience as an overlay until it earns return weight.
- The three head scores are nearly uncorrelated (max |pairwise rank correlation| 0.01), so an ensemble has diversification potential even though the individual return signals are weak.

## Risk prediction

| Model | Volatility IC | Vol t | Drawdown IC | DD t | Downside spread | Downside t |
|---|---:|---:|---:|---:|---:|---:|
| Resilience | -0.140 | -7.50 | -0.094 | -4.99 | -0.12% | -0.05 |
| Future link | +0.032 | +1.68 | +0.016 | +0.85 | +4.39% | +1.66 |
| Diffusion | -0.079 | -2.40 | -0.044 | -1.64 | +3.05% | +0.88 |
| Drop resilience | -0.015 | -0.68 | -0.007 | -0.38 | +5.49% | +2.03 |
| Drop future link | -0.154 | -7.11 | -0.104 | -5.31 | +2.80% | +1.03 |
| Drop diffusion | -0.097 | -4.43 | -0.070 | -3.51 | +2.44% | +1.00 |
| All three (0.5/0.3/0.2) | -0.116 | -4.98 | -0.078 | -3.89 | +4.02% | +1.48 |
| All three (equal) | -0.099 | -3.84 | -0.066 | -3.30 | +2.68% | +0.95 |
| Random | -0.023 | -1.59 | -0.024 | -1.40 | +2.68% | +1.14 |

Volatility IC is `Spearman(score, next-21d realized volatility)`: negative is good for a risk score. Drawdown IC is `Spearman(score, −max drawdown)`: negative means higher score → smaller drawdown. Downside spread is bottom-20 negative-return rate minus top-20 rate: positive means the top bucket had fewer down months.

## Head correlations

Average cross-sectional rank correlation across evaluation dates:

| | Resilience | Future link | Diffusion |
|---|---:|---:|---:|
| **Resilience** | +1.00 | -0.00 | +0.01 |
| **Future link** | -0.00 | +1.00 | -0.01 |
| **Diffusion** | +0.01 | -0.01 | +1.00 |

## Caveat

First joint head screen on the 100-name current-liquidity demo. Only 3.5 years of monthly folds, overlapping graph windows, and a current-universe selection bias. No multiple-testing correction; the long-short spread is a diagnostic with no transaction costs. The heads are graph proxies, not validated return forecasts; do not treat this as a buy list.
