# Point-in-time three-head evaluation — 2026-09-11

**146 non-overlapping monthly folds**, 2014-08-01 → 2026-09-11; up to 100 names per date; 21-session holding period; median 100 evaluated names (100–100).

Portfolio rule: equal-weight **top 20** long-only (the primary return question) and the same top/bottom 20 long-short diagnostic; rank buffer 0 names; costs at 10 bps, 25 bps per dollar traded.

Significance convention: `p1` is a one-sided Student-t p-value for the mean being positive across the 146 folds. Because folds are non-overlapping 21-session windows they are close to independent; the 95% interval is a moving-block bootstrap and may be wider for fat-tailed months.

## A. Long-only returns (primary)

Each row buys the model's top 20 names equal-weight and compares with the equal-weight universe on the same date. `Excess` is top-basket return minus that date's mean eligible return. The last column is the share of folds that beat equal-weight.

| Model | CAGR | Ann. vol | Sharpe | Max DD | Mean excess/mo | t | p1 | Beat EW |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Equal-weight universe | +14.77% | 16.54% | +0.92 | -23.54% | — | — | — | — |
| Future link (Δ PageRank) | +19.59% | 18.39% | +1.07 | -19.94% | +0.37% | +2.61 | 0.005 | 60% |
| Future link (expected PR) | +19.60% | 18.07% | +1.09 | -22.16% | +0.37% | +2.60 | 0.005 | 57% |
| Future link (Δ + expected) | +18.89% | 17.76% | +1.07 | -19.51% | +0.31% | +2.24 | 0.013 | 59% |
| Resilience | +14.23% | 15.38% | +0.95 | -24.00% | -0.05% | -0.37 | 0.644 | 51% |
| Diffusion | +16.58% | 18.70% | +0.92 | -20.34% | +0.16% | +0.77 | 0.220 | 47% |
| Current PageRank | +14.90% | 17.45% | +0.89 | -21.24% | +0.02% | +0.16 | 0.438 | 46% |
| Future link + Diffusion | +14.77% | 17.83% | +0.86 | -20.57% | +0.02% | +0.11 | 0.457 | 49% |
| Future link + Resilience | +13.12% | 16.03% | +0.85 | -22.42% | -0.13% | -0.92 | 0.820 | 49% |
| All three (equal) | +13.92% | 16.24% | +0.89 | -20.51% | -0.07% | -0.44 | 0.671 | 49% |
| All three (0.5/0.3/0.2) | +13.22% | 15.55% | +0.88 | -21.70% | -0.13% | -0.84 | 0.800 | 47% |
| Momentum (126d, skip 21d) | +16.66% | 20.10% | +0.87 | -23.25% | +0.19% | +0.69 | 0.247 | 53% |
| Low volatility | +11.24% | 12.28% | +0.93 | -18.12% | -0.31% | -1.19 | 0.882 | 50% |
| Low downside frequency | +15.72% | 16.20% | +0.99 | -18.26% | +0.07% | +0.30 | 0.384 | 58% |

### After 10 bps cost per dollar of long-side turnover

| Model | Net CAGR | Net Sharpe | Net mean excess/mo | 95% CI | t | p1 | Annual turnover |
|---|---:|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +17.39% | +0.97 | +0.21% | [-0.02%, +0.49%] | +1.50 | 0.068 | 3.19x |
| Future link (expected PR) | +18.45% | +1.03 | +0.29% | [+0.01%, +0.55%] | +2.03 | 0.022 | 1.81x |
| Future link (Δ + expected) | +17.19% | +0.99 | +0.19% | [-0.05%, +0.42%] | +1.37 | 0.087 | 2.38x |
| Resilience | +12.69% | +0.86 | -0.17% | [-0.46%, +0.11%] | -1.15 | 0.873 | 2.50x |
| Diffusion | +15.20% | +0.85 | +0.06% | [-0.35%, +0.52%] | +0.29 | 0.387 | 1.99x |
| Current PageRank | +13.40% | +0.81 | -0.09% | [-0.37%, +0.17%] | -0.61 | 0.727 | 2.24x |
| Future link + Diffusion | +12.85% | +0.77 | -0.13% | [-0.45%, +0.20%] | -0.83 | 0.797 | 2.86x |
| Future link + Resilience | +11.14% | +0.74 | -0.28% | [-0.51%, -0.04%] | -1.98 | 0.975 | 3.02x |
| All three (equal) | +12.11% | +0.79 | -0.20% | [-0.49%, +0.05%] | -1.34 | 0.908 | 2.73x |
| All three (0.5/0.3/0.2) | +11.46% | +0.78 | -0.26% | [-0.53%, +0.01%] | -1.71 | 0.956 | 2.72x |
| Momentum (126d, skip 21d) | +15.65% | +0.83 | +0.12% | [-0.32%, +0.61%] | +0.43 | 0.335 | 1.48x |
| Low volatility | +10.87% | +0.90 | -0.34% | [-0.75%, +0.09%] | -1.29 | 0.901 | 0.58x |
| Low downside frequency | +14.84% | +0.94 | +0.00% | [-0.38%, +0.40%] | +0.00 | 0.499 | 1.27x |

![Long-only equity curves](../../.local/heads_pit_equity.png)

![Resilience and future-link roles](../../.local/heads_resilience_future_link.png)

*Real PIT folds: future link is the return head; resilience is the volatility-risk head.*

## B. Long-short diagnostic

Gross and costed top-minus-bottom spreads. The short leg is not assumed implementable (borrow, locate, and short-sale constraints are omitted), so treat this as a ranking diagnostic rather than a portfolio.

| Model | Gross mean/mo | Gross Sharpe | t | p1 | Net @ 10 bps | Net Sharpe | p1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +0.51% | +0.69 | +2.39 | 0.009 | +0.19% | +0.26 | 0.187 |
| Future link (expected PR) | +0.38% | +0.45 | +1.56 | 0.061 | +0.19% | +0.23 | 0.211 |
| Future link (Δ + expected) | +0.39% | +0.48 | +1.66 | 0.050 | +0.15% | +0.18 | 0.262 |
| Resilience | -0.27% | -0.30 | -1.06 | 0.854 | -0.52% | -0.58 | 0.978 |
| Diffusion | +0.02% | +0.02 | +0.07 | 0.472 | -0.18% | -0.14 | 0.692 |
| Current PageRank | +0.12% | +0.15 | +0.51 | 0.304 | -0.10% | -0.12 | 0.657 |
| Future link + Diffusion | +0.03% | +0.03 | +0.09 | 0.462 | -0.26% | -0.25 | 0.807 |
| Future link + Resilience | -0.12% | -0.14 | -0.50 | 0.690 | -0.42% | -0.50 | 0.957 |
| All three (equal) | -0.14% | -0.14 | -0.49 | 0.687 | -0.41% | -0.41 | 0.923 |
| All three (0.5/0.3/0.2) | -0.27% | -0.29 | -1.01 | 0.842 | -0.54% | -0.58 | 0.978 |
| Momentum (126d, skip 21d) | +0.13% | +0.07 | +0.24 | 0.404 | -0.02% | -0.01 | 0.511 |
| Low volatility | -1.16% | -0.55 | -1.91 | 0.971 | -1.22% | -0.57 | 0.977 |
| Low downside frequency | +0.39% | +0.26 | +0.92 | 0.181 | +0.27% | +0.18 | 0.268 |

## C. Predictive and risk metrics

| Model | Return IC (t) | Vol-risk IC | DD-improvement IC | Downside spread | Turnover |
|---|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +0.009 (+1.04) | +0.003 | -0.006 | +0.68% | 3.19x |
| Future link (expected PR) | +0.014 (+1.48) | +0.030 | -0.027 | +2.98% | 1.81x |
| Future link (Δ + expected) | +0.015 (+1.74) | +0.027 | -0.026 | +0.86% | 2.38x |
| Resilience | -0.009 (-1.03) | +0.089 | -0.054 | +1.54% | 2.50x |
| Diffusion | -0.007 (-0.51) | +0.056 | -0.035 | +1.34% | 1.99x |
| Current PageRank | +0.009 (+0.94) | +0.020 | -0.018 | +1.54% | 2.24x |
| Future link + Diffusion | -0.000 (-0.02) | +0.039 | -0.025 | +0.51% | 2.86x |
| Future link + Resilience | -0.001 (-0.15) | +0.063 | -0.040 | +0.07% | 3.02x |
| All three (equal) | -0.002 (-0.15) | +0.078 | -0.050 | +0.68% | 2.73x |
| All three (0.5/0.3/0.2) | -0.003 (-0.29) | +0.087 | -0.057 | +0.41% | 2.72x |
| Momentum (126d, skip 21d) | +0.012 (+0.57) | +0.019 | -0.019 | +3.01% | 1.48x |
| Low volatility | -0.023 (-1.09) | +0.681 | -0.454 | +2.57% | 0.58x |
| Low downside frequency | +0.022 (+1.25) | +0.130 | -0.109 | +3.73% | 1.27x |

## D. Future-link method variants

The same retention/formation models are used three ways:

- **Δ PageRank:** PageRank of the selected next graph minus PageRank of the current graph.
- **Expected PR:** PageRank of the probability-weighted edge matrix (`retention + formation`). This is smoother and trades far less, so it pays lower costs.
- **Δ + expected blend:** average of the two percentile ranks.

| Variant | Net CAGR | Net Sharpe | Net excess/mo | t | p1 | Turnover |
|---|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | +17.39% | +0.97 | +0.21% | +1.50 | 0.068 | 3.19x |
| Future link (expected PR) | +18.45% | +1.03 | +0.29% | +2.03 | 0.022 | 1.81x |
| Future link (Δ + expected) | +17.19% | +0.99 | +0.19% | +1.37 | 0.087 | 2.38x |

## E. Paired tests against baselines

Paired fold-level differences use the same dates. `p1 raw` is a one-sided bootstrap test of mean > 0; `Holm p` corrects within the return family and within the risk family. Rows labelled `(vs zero)` test whether the head itself clears zero, which is the direct question for a return claim. Bootstrap p-values can differ slightly from the Student-t values in section A because they resample 12-fold blocks. Noise dominates: a high p-value means the data cannot distinguish the method from the baseline, not that the method was harmful.

| Comparison | Mean difference [95% CI] | p1 raw | Holm p |
|---|---:|---:|---:|
| Future link, net long-only excess @ 10 bps (vs zero) | +0.21% [+0.00%, +0.46%] | 0.048 | 0.241 |
| Future link expected PR, net long-only excess @ 10 bps (vs zero) | +0.29% [+0.04%, +0.51%] | 0.004 | 0.026 |
| Future link − momentum, net long-only excess @ 10 bps | +0.09% [-0.49%, +0.62%] | 0.395 | 0.920 |
| Future link expected PR − momentum, net long-only excess @ 10 bps | +0.17% [-0.50%, +0.72%] | 0.307 | 0.920 |
| Future link blend − momentum, net long-only excess @ 10 bps | +0.07% [-0.60%, +0.62%] | 0.432 | 0.920 |
| Future link − current PageRank, net long-only excess @ 10 bps | +0.30% [-0.04%, +0.66%] | 0.049 | 0.241 |
| Resilience volatility-risk IC (vs zero) | +0.089 [+0.065, +0.112] | <0.001 | <0.001 |
| Resilience − low-vol baseline, volatility-risk IC | -0.592 [-0.618, -0.565] | 1.000 | 1.000 |
| Diffusion downside spread (vs zero) | +1.34% [-1.54%, +4.08%] | 0.185 | 0.555 |
| Diffusion − low-downside baseline, downside spread | -2.40% [-6.13%, +1.58%] | 0.884 | 1.000 |

## F. Robustness across cohorts

The same code and dates on other eligible-cohort sizes, read from sibling reports. A result that only appears at one cohort size is a selection artifact, not a durable edge.

| Run | Folds | EW CAGR | Future link net CAGR / Sharpe | Net excess/mo (p1) | Expected PR net CAGR / Sharpe | Net excess/mo (p1) |
|---|---:|---:|---:|---:|---:|---:|
| 100 names (this run) | 146 | +14.77% | +17.39% / +0.97 | +0.21% (0.068) | +18.45% / +1.03 | +0.29% (0.022) |
| 200 names | 146 | +13.95% | +12.21% / +0.78 | -0.13% (0.805) | +13.45% / +0.80 | -0.02% (0.546) |
| 100 names · buffer 10 | 146 | +14.77% | +17.52% / +0.96 | +0.23% (0.071) | +17.77% / +1.02 | +0.23% (0.036) |

## Readout

- **Future link long-only:** gross CAGR +19.59% (Sharpe +1.07); net of 10 bps, CAGR +17.39% (Sharpe +0.97). Mean net excess over equal-weight is +0.21%/mo (t +1.50, p1 0.068).
- **Equal-weight benchmark:** CAGR +14.77%, Sharpe +0.92, max drawdown -23.54%. A model below this line did not beat simply holding the eligible universe.
- **Robustness:** 200 names: -0.13%/mo (p1 0.805); 100 names · buffer 10: +0.23%/mo (p1 0.071). The sign does not survive every cohort, so the edge is cohort-specific rather than durable.
- **Resilience:** vol-risk IC +0.089, drawdown-improvement IC -0.054, net long-only Sharpe +0.86. It is a risk ranking, not a return signal.
- **Diffusion:** downside spread +1.34%, net long-only Sharpe +0.85. Its return contribution is not distinguishable from zero here.
- Costs are charged on long-side turnover for the long-only rows and on both legs for the long-short rows. Market impact, borrow, taxes, and capacity are omitted, so the long-short net numbers remain optimistic.
- Do not select blend weights from this report; the weight grid belongs to `heads-eval-expanded`.

## Design and caveats

At each date, the universe is reselected from then-current S&P membership using a trailing 126-session adjusted-close × reported-volume proxy. The scoreable set requires 126 complete trailing return observations; median scoreable coverage was 97.9% of then-current members. The test then takes up to 100 of those eligible names by this liquidity proxy. Cached historical closes may be split-adjusted while volume is not, so the proxy can mis-rank names around splits. Graph construction uses observed returns only. Forward labels use the canonical total-loss-on-death panel where available; unpriceable names cannot receive graph scores, so results apply to liquid, priceable constituents rather than the entire index.

Costs are charged at 10 bps, 25 bps per dollar traded. The uncertainty intervals use a six-fold moving-block bootstrap. The t-tests assume fold means are approximately independent; non-overlapping windows make that reasonable but do not correct for cross-sectional dependence within a month.

**This is not a blind holdout.** Earlier reports already examined overlapping dates, and source membership is quarterly. Treat the results as a stronger retrospective screen, not as proof of investable alpha. A genuinely confirmatory test needs new future data or a holdout whose outcomes remain unseen during model/design decisions.

Generated files: `data/demo/head_pit_eval.json`, `data/demo/head_pit_eval.md`, `data/demo/head_pit_eval.csv`.
