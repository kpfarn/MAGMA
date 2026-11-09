# Point-in-time three-head evaluation — 2026-09-11

**146 non-overlapping monthly folds**, 2014-08-01 → 2026-09-11; up to 100 names per date; 21-session holding period; median 100 evaluated names (100–100).

Portfolio rule: equal-weight **top 20** long-only (the primary return question) and the same top/bottom 20 long-short diagnostic; rank buffer 10 names; costs at 10 bps, 25 bps per dollar traded.

Significance convention: `p1` is a one-sided Student-t p-value for the mean being positive across the 146 folds. Because folds are non-overlapping 21-session windows they are close to independent; the 95% interval is a moving-block bootstrap and may be wider for fat-tailed months.

## A. Long-only returns (primary)

Each row buys the model's top 20 names equal-weight and compares with the equal-weight universe on the same date. `Excess` is top-basket return minus that date's mean eligible return. The last column is the share of folds that beat equal-weight.

| Model | CAGR | Ann. vol | Sharpe | Max DD | Mean excess/mo | t | p1 | Beat EW |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Equal-weight universe | +14.77% | 16.54% | +0.92 | -23.54% | — | — | — | — |
| Future link (Δ PageRank) | +19.43% | 18.75% | +1.04 | -20.74% | +0.36% | +2.35 | 0.010 | 60% |
| Future link (expected PR) | +18.56% | 17.65% | +1.06 | -22.49% | +0.29% | +2.26 | 0.013 | 58% |
| Future link (Δ + expected) | +18.14% | 17.96% | +1.02 | -20.86% | +0.26% | +1.90 | 0.030 | 59% |
| Resilience | +12.07% | 15.29% | +0.82 | -23.65% | -0.22% | -1.28 | 0.899 | 47% |
| Diffusion | +16.34% | 18.49% | +0.91 | -21.93% | +0.14% | +0.70 | 0.242 | 52% |
| Current PageRank | +16.22% | 17.42% | +0.95 | -21.16% | +0.12% | +0.90 | 0.186 | 51% |
| Future link + Diffusion | +16.68% | 18.40% | +0.93 | -21.24% | +0.16% | +0.99 | 0.162 | 49% |
| Future link + Resilience | +13.75% | 15.49% | +0.91 | -21.44% | -0.09% | -0.65 | 0.741 | 52% |
| All three (equal) | +14.63% | 16.05% | +0.93 | -20.90% | -0.02% | -0.11 | 0.545 | 47% |
| All three (0.5/0.3/0.2) | +13.00% | 15.25% | +0.88 | -22.23% | -0.15% | -0.95 | 0.828 | 45% |
| Momentum (126d, skip 21d) | +17.05% | 20.73% | +0.87 | -30.53% | +0.23% | +0.79 | 0.215 | 51% |
| Low volatility | +11.41% | 12.11% | +0.96 | -17.11% | -0.30% | -1.17 | 0.879 | 48% |
| Low downside frequency | +16.55% | 16.25% | +1.03 | -18.61% | +0.13% | +0.56 | 0.289 | 58% |

### After 10 bps cost per dollar of long-side turnover

| Model | Net CAGR | Net Sharpe | Net mean excess/mo | 95% CI | t | p1 | Annual turnover |
|---|---:|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +17.52% | +0.96 | +0.23% | [-0.04%, +0.52%] | +1.47 | 0.071 | 2.85x |
| Future link (expected PR) | +17.77% | +1.02 | +0.23% | [-0.04%, +0.48%] | +1.81 | 0.036 | 1.27x |
| Future link (Δ + expected) | +16.83% | +0.96 | +0.17% | [-0.09%, +0.42%] | +1.22 | 0.113 | 1.87x |
| Resilience | +10.85% | +0.75 | -0.31% | [-0.62%, +0.00%] | -1.82 | 0.965 | 2.01x |
| Diffusion | +15.34% | +0.87 | +0.07% | [-0.37%, +0.54%] | +0.33 | 0.369 | 1.47x |
| Current PageRank | +15.07% | +0.90 | +0.03% | [-0.23%, +0.29%] | +0.26 | 0.398 | 1.74x |
| Future link + Diffusion | +15.12% | +0.86 | +0.05% | [-0.30%, +0.41%] | +0.30 | 0.381 | 2.35x |
| Future link + Resilience | +12.13% | +0.82 | -0.21% | [-0.44%, +0.01%] | -1.52 | 0.935 | 2.56x |
| All three (equal) | +13.16% | +0.85 | -0.13% | [-0.41%, +0.13%] | -0.81 | 0.790 | 2.22x |
| All three (0.5/0.3/0.2) | +11.61% | +0.80 | -0.25% | [-0.50%, +0.01%] | -1.62 | 0.946 | 2.20x |
| Momentum (126d, skip 21d) | +16.36% | +0.84 | +0.18% | [-0.30%, +0.72%] | +0.62 | 0.268 | 1.03x |
| Low volatility | +11.25% | +0.94 | -0.31% | [-0.72%, +0.09%] | -1.22 | 0.888 | 0.28x |
| Low downside frequency | +16.01% | +1.00 | +0.09% | [-0.29%, +0.47%] | +0.38 | 0.351 | 0.80x |

![Long-only equity curves](../../.local/heads_pit_equity.png)

## B. Long-short diagnostic

Gross and costed top-minus-bottom spreads. The short leg is not assumed implementable (borrow, locate, and short-sale constraints are omitted), so treat this as a ranking diagnostic rather than a portfolio.

| Model | Gross mean/mo | Gross Sharpe | t | p1 | Net @ 10 bps | Net Sharpe | p1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +0.55% | +0.70 | +2.45 | 0.008 | +0.27% | +0.34 | 0.118 |
| Future link (expected PR) | +0.17% | +0.21 | +0.74 | 0.230 | +0.04% | +0.05 | 0.429 |
| Future link (Δ + expected) | +0.33% | +0.40 | +1.39 | 0.083 | +0.14% | +0.17 | 0.275 |
| Resilience | -0.52% | -0.52 | -1.81 | 0.964 | -0.72% | -0.72 | 0.994 |
| Diffusion | -0.11% | -0.09 | -0.33 | 0.628 | -0.26% | -0.22 | 0.775 |
| Current PageRank | +0.15% | +0.19 | +0.65 | 0.258 | -0.03% | -0.03 | 0.547 |
| Future link + Diffusion | +0.17% | +0.16 | +0.56 | 0.289 | -0.06% | -0.06 | 0.577 |
| Future link + Resilience | -0.16% | -0.19 | -0.68 | 0.750 | -0.41% | -0.51 | 0.960 |
| All three (equal) | -0.20% | -0.20 | -0.71 | 0.760 | -0.42% | -0.43 | 0.930 |
| All three (0.5/0.3/0.2) | -0.23% | -0.26 | -0.90 | 0.814 | -0.45% | -0.50 | 0.958 |
| Momentum (126d, skip 21d) | +0.34% | +0.18 | +0.63 | 0.266 | +0.24% | +0.13 | 0.331 |
| Low volatility | -1.14% | -0.54 | -1.88 | 0.969 | -1.17% | -0.55 | 0.972 |
| Low downside frequency | +0.35% | +0.24 | +0.82 | 0.206 | +0.27% | +0.18 | 0.264 |

## C. Predictive and risk metrics

| Model | Return IC (t) | Vol-risk IC | DD-improvement IC | Downside spread | Turnover |
|---|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +0.009 (+1.04) | +0.003 | -0.006 | +1.34% | 2.85x |
| Future link (expected PR) | +0.014 (+1.48) | +0.030 | -0.027 | +1.34% | 1.27x |
| Future link (Δ + expected) | +0.015 (+1.74) | +0.027 | -0.026 | +0.82% | 1.87x |
| Resilience | -0.009 (-1.03) | +0.089 | -0.054 | +0.24% | 2.01x |
| Diffusion | -0.007 (-0.51) | +0.056 | -0.035 | +1.03% | 1.47x |
| Current PageRank | +0.009 (+0.94) | +0.020 | -0.018 | +1.30% | 1.74x |
| Future link + Diffusion | -0.000 (-0.02) | +0.039 | -0.025 | +1.30% | 2.35x |
| Future link + Resilience | -0.001 (-0.15) | +0.063 | -0.040 | +1.20% | 2.56x |
| All three (equal) | -0.002 (-0.15) | +0.078 | -0.050 | +1.13% | 2.22x |
| All three (0.5/0.3/0.2) | -0.003 (-0.29) | +0.087 | -0.057 | +1.13% | 2.20x |
| Momentum (126d, skip 21d) | +0.012 (+0.57) | +0.019 | -0.019 | +3.70% | 1.03x |
| Low volatility | -0.023 (-1.09) | +0.681 | -0.454 | +2.47% | 0.28x |
| Low downside frequency | +0.022 (+1.25) | +0.130 | -0.109 | +3.66% | 0.80x |

## D. Future-link method variants

The same retention/formation models are used three ways:

- **Δ PageRank:** PageRank of the selected next graph minus PageRank of the current graph.
- **Expected PR:** PageRank of the probability-weighted edge matrix (`retention + formation`). This is smoother and trades far less, so it pays lower costs.
- **Δ + expected blend:** average of the two percentile ranks.

| Variant | Net CAGR | Net Sharpe | Net excess/mo | t | p1 | Turnover |
|---|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +17.52% | +0.96 | +0.23% | +1.47 | 0.071 | 2.85x |
| Future link (expected PR) | +17.77% | +1.02 | +0.23% | +1.81 | 0.036 | 1.27x |
| Future link (Δ + expected) | +16.83% | +0.96 | +0.17% | +1.22 | 0.113 | 1.87x |

## E. Paired tests against baselines

Paired fold-level differences use the same dates. `p1 raw` is a one-sided bootstrap test of mean > 0; `Holm p` corrects within the return family and within the risk family. Rows labelled `(vs zero)` test whether the head itself clears zero, which is the direct question for a return claim. Bootstrap p-values can differ slightly from the Student-t values in section A because they resample 12-fold blocks. Noise dominates: a high p-value means the data cannot distinguish the method from the baseline, not that the method was harmful.

| Comparison | Mean difference [95% CI] | p1 raw | Holm p |
|---|---:|---:|---:|
| Future link, net long-only excess @ 10 bps (vs zero) | +0.23% [-0.01%, +0.49%] | 0.045 | 0.226 |
| Future link expected PR, net long-only excess @ 10 bps (vs zero) | +0.23% [-0.01%, +0.47%] | 0.027 | 0.160 |
| Future link − momentum, net long-only excess @ 10 bps | +0.05% [-0.62%, +0.62%] | 0.468 | 1.000 |
| Future link expected PR − momentum, net long-only excess @ 10 bps | +0.05% [-0.65%, +0.64%] | 0.455 | 1.000 |
| Future link blend − momentum, net long-only excess @ 10 bps | -0.02% [-0.67%, +0.54%] | 0.538 | 1.000 |
| Future link − current PageRank, net long-only excess @ 10 bps | +0.19% [-0.08%, +0.48%] | 0.091 | 0.365 |
| Resilience volatility-risk IC (vs zero) | +0.089 [+0.065, +0.112] | <0.001 | <0.001 |
| Resilience − low-vol baseline, volatility-risk IC | -0.592 [-0.618, -0.565] | 1.000 | 1.000 |
| Diffusion downside spread (vs zero) | +1.03% [-1.68%, +3.97%] | 0.245 | 0.735 |
| Diffusion − low-downside baseline, downside spread | -2.64% [-6.44%, +1.20%] | 0.910 | 1.000 |

## F. Robustness across cohorts

The same code and dates on other eligible-cohort sizes, read from sibling reports. A result that only appears at one cohort size is a selection artifact, not a durable edge.

| Run | Folds | EW CAGR | Future link net CAGR / Sharpe | Net excess/mo (p1) | Expected PR net CAGR / Sharpe | Net excess/mo (p1) |
|---|---:|---:|---:|---:|---:|---:|
| 100 names · buffer 10 (this run) | 146 | +14.77% | +17.52% / +0.96 | +0.23% (0.071) | +17.77% / +1.02 | +0.23% (0.036) |
| 100 names | 146 | +14.77% | +17.39% / +0.97 | +0.21% (0.068) | +18.45% / +1.03 | +0.29% (0.022) |
| 200 names | 146 | +13.95% | +12.21% / +0.78 | -0.13% (0.805) | +13.45% / +0.80 | -0.02% (0.546) |

## Readout

- **Future link long-only:** gross CAGR +19.43% (Sharpe +1.04); net of 10 bps, CAGR +17.52% (Sharpe +0.96). Mean net excess over equal-weight is +0.23%/mo (t +1.47, p1 0.071).
- **Equal-weight benchmark:** CAGR +14.77%, Sharpe +0.92, max drawdown -23.54%. A model below this line did not beat simply holding the eligible universe.
- **Robustness:** 100 names: +0.21%/mo (p1 0.068); 200 names: -0.13%/mo (p1 0.805). The sign does not survive every cohort, so the edge is cohort-specific rather than durable.
- **Resilience:** vol-risk IC +0.089, drawdown-improvement IC -0.054, net long-only Sharpe +0.75. It is a risk ranking, not a return signal.
- **Diffusion:** downside spread +1.03%, net long-only Sharpe +0.87. Its return contribution is not distinguishable from zero here.
- Costs are charged on long-side turnover for the long-only rows and on both legs for the long-short rows. Market impact, borrow, taxes, and capacity are omitted, so the long-short net numbers remain optimistic.
- Do not select blend weights from this report; the weight grid belongs to `heads-eval-expanded`.

## Design and caveats

At each date, the universe is reselected from then-current S&P membership using a trailing 126-session adjusted-close × reported-volume proxy. The scoreable set requires 126 complete trailing return observations; median scoreable coverage was 97.9% of then-current members. The test then takes up to 100 of those eligible names by this liquidity proxy. Cached historical closes may be split-adjusted while volume is not, so the proxy can mis-rank names around splits. Graph construction uses observed returns only. Forward labels use the canonical total-loss-on-death panel where available; unpriceable names cannot receive graph scores, so results apply to liquid, priceable constituents rather than the entire index.

Costs are charged at 10 bps, 25 bps per dollar traded. The uncertainty intervals use a six-fold moving-block bootstrap. The t-tests assume fold means are approximately independent; non-overlapping windows make that reasonable but do not correct for cross-sectional dependence within a month.

**This is not a blind holdout.** Earlier reports already examined overlapping dates, and source membership is quarterly. Treat the results as a stronger retrospective screen, not as proof of investable alpha. A genuinely confirmatory test needs new future data or a holdout whose outcomes remain unseen during model/design decisions.

Generated files: `data/demo/head_pit_eval_buffer10.json`, `data/demo/head_pit_eval_buffer10.md`, `data/demo/head_pit_eval_buffer10.csv`.
