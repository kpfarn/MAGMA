# Point-in-time three-head evaluation — 2026-09-11

**146 non-overlapping monthly folds**, 2014-08-01 → 2026-09-11; up to 200 names per date; 21-session holding period; median 200 evaluated names (200–200).

Portfolio rule: equal-weight **top 20** long-only (the primary return question) and the same top/bottom 20 long-short diagnostic; rank buffer 0 names; costs at 10 bps, 25 bps per dollar traded.

Significance convention: `p1` is a one-sided Student-t p-value for the mean being positive across the 146 folds. Because folds are non-overlapping 21-session windows they are close to independent; the 95% interval is a moving-block bootstrap and may be wider for fat-tailed months.

## A. Long-only returns (primary)

Each row buys the model's top 20 names equal-weight and compares with the equal-weight universe on the same date. `Excess` is top-basket return minus that date's mean eligible return. The last column is the share of folds that beat equal-weight.

| Model | CAGR | Ann. vol | Sharpe | Max DD | Mean excess/mo | t | p1 | Beat EW |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Equal-weight universe | +13.95% | 16.33% | +0.89 | -27.85% | — | — | — | — |
| Future link (Δ PageRank) | +14.33% | 16.52% | +0.90 | -24.59% | +0.03% | +0.20 | 0.421 | 48% |
| Future link (expected PR) | +14.67% | 17.78% | +0.86 | -26.11% | +0.07% | +0.51 | 0.305 | 53% |
| Future link (Δ + expected) | +17.22% | 17.28% | +1.01 | -24.54% | +0.25% | +1.72 | 0.044 | 56% |
| Resilience | +11.86% | 14.01% | +0.88 | -28.57% | -0.18% | -1.00 | 0.841 | 48% |
| Diffusion | +11.02% | 18.85% | +0.65 | -29.06% | -0.19% | -0.92 | 0.820 | 44% |
| Current PageRank | +13.89% | 17.87% | +0.82 | -25.35% | +0.02% | +0.11 | 0.455 | 49% |
| Future link + Diffusion | +14.18% | 16.84% | +0.87 | -20.34% | +0.02% | +0.13 | 0.448 | 50% |
| Future link + Resilience | +13.04% | 13.76% | +0.96 | -23.08% | -0.10% | -0.66 | 0.745 | 50% |
| All three (equal) | +13.46% | 15.93% | +0.88 | -23.19% | -0.04% | -0.25 | 0.598 | 46% |
| All three (0.5/0.3/0.2) | +13.69% | 14.98% | +0.94 | -26.23% | -0.04% | -0.24 | 0.593 | 45% |
| Momentum (126d, skip 21d) | +18.48% | 21.87% | +0.89 | -30.72% | +0.42% | +1.25 | 0.107 | 62% |
| Low volatility | +10.14% | 11.49% | +0.90 | -17.26% | -0.34% | -1.24 | 0.891 | 45% |
| Low downside frequency | +15.64% | 15.97% | +1.00 | -18.88% | +0.12% | +0.51 | 0.305 | 53% |

### After 10 bps cost per dollar of long-side turnover

| Model | Net CAGR | Net Sharpe | Net mean excess/mo | 95% CI | t | p1 | Annual turnover |
|---|---:|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +12.21% | +0.78 | -0.13% | [-0.41%, +0.16%] | -0.86 | 0.805 | 3.35x |
| Future link (expected PR) | +13.45% | +0.80 | -0.02% | [-0.29%, +0.25%] | -0.12 | 0.546 | 2.15x |
| Future link (Δ + expected) | +15.56% | +0.93 | +0.13% | [-0.16%, +0.42%] | +0.89 | 0.188 | 2.72x |
| Resilience | +10.01% | +0.75 | -0.32% | [-0.73%, +0.02%] | -1.77 | 0.960 | 2.98x |
| Diffusion | +9.36% | +0.57 | -0.31% | [-0.70%, +0.11%] | -1.55 | 0.938 | 2.44x |
| Current PageRank | +12.36% | +0.74 | -0.10% | [-0.36%, +0.18%] | -0.66 | 0.743 | 2.46x |
| Future link + Diffusion | +12.02% | +0.76 | -0.14% | [-0.42%, +0.14%] | -0.85 | 0.801 | 3.21x |
| Future link + Resilience | +10.85% | +0.82 | -0.26% | [-0.52%, -0.01%] | -1.75 | 0.959 | 3.34x |
| All three (equal) | +11.33% | +0.75 | -0.20% | [-0.55%, +0.15%] | -1.17 | 0.878 | 3.20x |
| All three (0.5/0.3/0.2) | +11.55% | +0.81 | -0.20% | [-0.50%, +0.14%] | -1.25 | 0.893 | 3.22x |
| Momentum (126d, skip 21d) | +17.25% | +0.84 | +0.33% | [-0.27%, +0.97%] | +0.98 | 0.163 | 1.69x |
| Low volatility | +9.67% | +0.86 | -0.38% | [-0.82%, +0.05%] | -1.37 | 0.913 | 0.67x |
| Low downside frequency | +14.60% | +0.94 | +0.04% | [-0.32%, +0.43%] | +0.18 | 0.427 | 1.53x |

![Long-only equity curves](../../.local/heads_pit_equity.png)

## B. Long-short diagnostic

Gross and costed top-minus-bottom spreads. The short leg is not assumed implementable (borrow, locate, and short-sale constraints are omitted), so treat this as a ranking diagnostic rather than a portfolio.

| Model | Gross mean/mo | Gross Sharpe | t | p1 | Net @ 10 bps | Net Sharpe | p1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +0.06% | +0.08 | +0.28 | 0.389 | -0.27% | -0.34 | 0.880 |
| Future link (expected PR) | +0.13% | +0.16 | +0.56 | 0.289 | -0.08% | -0.10 | 0.634 |
| Future link (Δ + expected) | +0.27% | +0.38 | +1.31 | 0.095 | +0.00% | +0.00 | 0.499 |
| Resilience | -0.22% | -0.24 | -0.85 | 0.802 | -0.52% | -0.57 | 0.976 |
| Diffusion | -0.14% | -0.11 | -0.39 | 0.651 | -0.38% | -0.31 | 0.857 |
| Current PageRank | +0.04% | +0.05 | +0.17 | 0.434 | -0.21% | -0.27 | 0.827 |
| Future link + Diffusion | -0.04% | -0.04 | -0.12 | 0.549 | -0.36% | -0.35 | 0.888 |
| Future link + Resilience | -0.25% | -0.30 | -1.04 | 0.850 | -0.59% | -0.69 | 0.991 |
| All three (equal) | -0.19% | -0.20 | -0.70 | 0.758 | -0.51% | -0.54 | 0.968 |
| All three (0.5/0.3/0.2) | -0.21% | -0.25 | -0.87 | 0.807 | -0.53% | -0.63 | 0.985 |
| Momentum (126d, skip 21d) | +0.37% | +0.17 | +0.60 | 0.275 | +0.20% | +0.09 | 0.373 |
| Low volatility | -1.09% | -0.42 | -1.47 | 0.929 | -1.16% | -0.45 | 0.940 |
| Low downside frequency | +0.31% | +0.18 | +0.64 | 0.261 | +0.15% | +0.09 | 0.375 |

## C. Predictive and risk metrics

| Model | Return IC (t) | Vol-risk IC | DD-improvement IC | Downside spread | Turnover |
|---|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +0.007 (+1.06) | +0.011 | -0.009 | +0.79% | 3.35x |
| Future link (expected PR) | +0.009 (+1.35) | +0.014 | -0.016 | -0.21% | 2.15x |
| Future link (Δ + expected) | +0.011 (+1.62) | +0.022 | -0.021 | +0.62% | 2.72x |
| Resilience | -0.010 (-1.23) | +0.105 | -0.062 | -1.03% | 2.98x |
| Diffusion | -0.009 (-0.81) | +0.042 | -0.024 | -0.96% | 2.44x |
| Current PageRank | +0.010 (+1.44) | +0.004 | -0.008 | -0.07% | 2.46x |
| Future link + Diffusion | -0.002 (-0.17) | +0.037 | -0.024 | -0.99% | 3.21x |
| Future link + Resilience | -0.001 (-0.18) | +0.082 | -0.051 | -0.62% | 3.34x |
| All three (equal) | -0.005 (-0.57) | +0.089 | -0.055 | -0.45% | 3.20x |
| All three (0.5/0.3/0.2) | -0.006 (-0.71) | +0.104 | -0.064 | -0.72% | 3.22x |
| Momentum (126d, skip 21d) | +0.006 (+0.34) | +0.049 | -0.045 | +3.22% | 1.69x |
| Low volatility | -0.019 (-0.91) | +0.678 | -0.444 | +4.55% | 0.67x |
| Low downside frequency | +0.013 (+0.83) | +0.164 | -0.122 | +3.63% | 1.53x |

## D. Future-link method variants

The same retention/formation models are used three ways:

- **Δ PageRank:** PageRank of the selected next graph minus PageRank of the current graph.
- **Expected PR:** PageRank of the probability-weighted edge matrix (`retention + formation`). This is smoother and trades far less, so it pays lower costs.
- **Δ + expected blend:** average of the two percentile ranks.

| Variant | Net CAGR | Net Sharpe | Net excess/mo | t | p1 | Turnover |
|---|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +12.21% | +0.78 | -0.13% | -0.86 | 0.805 | 3.35x |
| Future link (expected PR) | +13.45% | +0.80 | -0.02% | -0.12 | 0.546 | 2.15x |
| Future link (Δ + expected) | +15.56% | +0.93 | +0.13% | +0.89 | 0.188 | 2.72x |

## E. Paired tests against baselines

Paired fold-level differences use the same dates. `p1 raw` is a one-sided bootstrap test of mean > 0; `Holm p` corrects within the return family and within the risk family. Rows labelled `(vs zero)` test whether the head itself clears zero, which is the direct question for a return claim. Bootstrap p-values can differ slightly from the Student-t values in section A because they resample 12-fold blocks. Noise dominates: a high p-value means the data cannot distinguish the method from the baseline, not that the method was harmful.

| Comparison | Mean difference [95% CI] | p1 raw | Holm p |
|---|---:|---:|---:|
| Future link, net long-only excess @ 10 bps (vs zero) | -0.13% [-0.40%, +0.14%] | 0.828 | 1.000 |
| Future link expected PR, net long-only excess @ 10 bps (vs zero) | -0.02% [-0.25%, +0.20%] | 0.562 | 1.000 |
| Future link − momentum, net long-only excess @ 10 bps | -0.46% [-1.23%, +0.23%] | 0.898 | 1.000 |
| Future link expected PR − momentum, net long-only excess @ 10 bps | -0.35% [-1.01%, +0.24%] | 0.869 | 1.000 |
| Future link blend − momentum, net long-only excess @ 10 bps | -0.20% [-0.88%, +0.43%] | 0.740 | 1.000 |
| Future link − current PageRank, net long-only excess @ 10 bps | -0.03% [-0.33%, +0.27%] | 0.578 | 1.000 |
| Resilience volatility-risk IC (vs zero) | +0.105 [+0.086, +0.124] | <0.001 | <0.001 |
| Resilience − low-vol baseline, volatility-risk IC | -0.573 [-0.599, -0.547] | 1.000 | 1.000 |
| Diffusion downside spread (vs zero) | -0.96% [-4.76%, +2.50%] | 0.707 | 1.000 |
| Diffusion − low-downside baseline, downside spread | -4.59% [-9.42%, -0.34%] | 0.970 | 1.000 |

## F. Robustness across cohorts

The same code and dates on other eligible-cohort sizes, read from sibling reports. A result that only appears at one cohort size is a selection artifact, not a durable edge.

| Run | Folds | EW CAGR | Future link net CAGR / Sharpe | Net excess/mo (p1) | Expected PR net CAGR / Sharpe | Net excess/mo (p1) |
|---|---:|---:|---:|---:|---:|---:|
| 200 names (this run) | 146 | +13.95% | +12.21% / +0.78 | -0.13% (0.805) | +13.45% / +0.80 | -0.02% (0.546) |
| 100 names | 146 | +14.77% | +17.39% / +0.97 | +0.21% (0.068) | +18.45% / +1.03 | +0.29% (0.022) |
| 100 names · buffer 10 | 146 | +14.77% | +17.52% / +0.96 | +0.23% (0.071) | +17.77% / +1.02 | +0.23% (0.036) |

## Readout

- **Future link long-only:** gross CAGR +14.33% (Sharpe +0.90); net of 10 bps, CAGR +12.21% (Sharpe +0.78). Mean net excess over equal-weight is -0.13%/mo (t -0.86, p1 0.805).
- **Equal-weight benchmark:** CAGR +13.95%, Sharpe +0.89, max drawdown -27.85%. A model below this line did not beat simply holding the eligible universe.
- **Robustness:** 100 names: +0.21%/mo (p1 0.068); 100 names · buffer 10: +0.23%/mo (p1 0.071). The sign does not survive every cohort, so the edge is cohort-specific rather than durable.
- **Resilience:** vol-risk IC +0.105, drawdown-improvement IC -0.062, net long-only Sharpe +0.75. It is a risk ranking, not a return signal.
- **Diffusion:** downside spread -0.96%, net long-only Sharpe +0.57. Its return contribution is not distinguishable from zero here.
- Costs are charged on long-side turnover for the long-only rows and on both legs for the long-short rows. Market impact, borrow, taxes, and capacity are omitted, so the long-short net numbers remain optimistic.
- Do not select blend weights from this report; the weight grid belongs to `heads-eval-expanded`.

## Design and caveats

At each date, the universe is reselected from then-current S&P membership using a trailing 126-session adjusted-close × reported-volume proxy. The scoreable set requires 126 complete trailing return observations; median scoreable coverage was 97.9% of then-current members. The test then takes up to 200 of those eligible names by this liquidity proxy. Cached historical closes may be split-adjusted while volume is not, so the proxy can mis-rank names around splits. Graph construction uses observed returns only. Forward labels use the canonical total-loss-on-death panel where available; unpriceable names cannot receive graph scores, so results apply to liquid, priceable constituents rather than the entire index.

Costs are charged at 10 bps, 25 bps per dollar traded. The uncertainty intervals use a six-fold moving-block bootstrap. The t-tests assume fold means are approximately independent; non-overlapping windows make that reasonable but do not correct for cross-sectional dependence within a month.

**This is not a blind holdout.** Earlier reports already examined overlapping dates, and source membership is quarterly. Treat the results as a stronger retrospective screen, not as proof of investable alpha. A genuinely confirmatory test needs new future data or a holdout whose outcomes remain unseen during model/design decisions.

Generated files: `data/demo/head_pit_eval_200.json`, `data/demo/head_pit_eval_200.md`, `data/demo/head_pit_eval_200.csv`.
