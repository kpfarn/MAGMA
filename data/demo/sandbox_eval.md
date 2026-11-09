# Future-link sandbox evaluation

Protocol `head-sandbox-v1`; generated 2026-11-09T12:40:06+00:00. Folds: 146 (2014-08-01 → 2026-09-11).

The locked `three-head-forward-v4` ledger is untouched. This report is an exploratory development gate and must not be pooled with the prospective result.

## Frozen split

| Split | Start | End | Folds |
|---|---|---|---:|
| development | 2014-08-01 | 2021-12-31 | 89 |
| validation | 2022-01-01 | 2023-12-31 | 24 |
| holdout | 2024-01-01 | 2026-12-31 | 33 |

## Gate results

A candidate passes only if **all** checks pass on the holdout: incremental net excess versus momentum ≥ +0.30%/mo, one-sided p < 0.05, deflated Sharpe ≥ 0.95, style-neutral alpha t ≥ 1.645, positive in development and validation, and non-negative on the 200-name cohort.

| Candidate | Holdout vs momentum | p1 | Alpha | Alpha t | Deflated Sharpe | Verdict |
|---|---:|---:|---:|---:|---:|---|
| Future link (Δ PageRank) | -0.61% | 0.749 | +0.24% | +0.67 | 0.075 | **fail**
| Future link (expected PR) | -0.55% | 0.706 | -0.53% | -1.21 | 0.102 | **fail**
| Future link (Δ) − momentum | — | — | — | — | — | **not run** |
| Future link (expected) − momentum | — | — | — | — | — | **not run** |

- `Future link (Δ PageRank)` failed: effect, p_value, deflated_sharpe, factor_alpha, sign_consistency, wide_cohort.
- `Future link (expected PR)` failed: effect, p_value, deflated_sharpe, factor_alpha, sign_consistency, wide_cohort.
- `Future link (Δ) − momentum` was not run: variant scores require a sandbox rerun with a rebuilt market panel.
- `Future link (expected) − momentum` was not run: variant scores require a sandbox rerun with a rebuilt market panel.

## Split detail

| Candidate | Split | Folds | Net CAGR | Net Sharpe | Net excess/mo | p1 | vs momentum/mo | p1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | development | 89 | +19.48% | +0.99 | +0.26% | 0.093 | +0.38% | 0.059 |
| Future link (Δ PageRank) | validation | 24 | +5.01% | +0.35 | +0.31% | 0.130 | -0.02% | 0.533 |
| Future link (Δ PageRank) | holdout | 33 | +21.37% | +1.57 | +0.02% | 0.477 | -0.61% | 0.745 |
| Future link (expected PR) | development | 89 | +21.94% | +1.16 | +0.41% | 0.005 | +0.54% | 0.005 |
| Future link (expected PR) | validation | 24 | +2.28% | +0.21 | +0.10% | 0.401 | -0.23% | 0.663 |
| Future link (expected PR) | holdout | 33 | +21.88% | +1.38 | +0.08% | 0.418 | -0.55% | 0.707 |

## Factor-neutral alpha (holdout)

Factors: equal-weight market, momentum long-short, low-volatility long-short, low-downside long-short. Size and value are unavailable in this data contract.

| Candidate | Alpha/mo | t | R² | Rank |
|---|---:|---:|---:|---:|
| Future link (Δ PageRank) | +0.24% | +0.67 | 0.09 | 5 |
| Future link (expected PR) | -0.53% | -1.21 | 0.19 | 5 |
| Future link (Δ) − momentum | — | +nan | nan | — |
| Future link (expected) − momentum | — | +nan | nan | — |

## Multiple-testing ledger

42 historical trials are counted in the deflated-Sharpe null. The list is in `data/demo/experiment_log.json`; it is append-only.

Retrospective split, not a blind holdout: earlier reports inspected overlapping dates. Use this gate to reject weak candidates, never to promote one on its own. A passing candidate still requires a fresh prospective protocol.
