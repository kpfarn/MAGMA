# Future-link sandbox evaluation

Protocol `head-sandbox-v1`; generated 2026-11-09T16:22:17+00:00. Folds: 146 (2014-08-01 → 2026-09-11).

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
| Future link (Δ PageRank) | -1.03% | 0.828 | +0.03% | +0.08 | 0.005 | **fail**
| Future link (expected PR) | -0.93% | 0.801 | -0.03% | -0.06 | 0.012 | **fail**
| Future link (Δ) − momentum | -1.08% | 0.878 | -0.10% | -0.28 | 0.003 | **fail**
| Future link (expected) − momentum | -0.85% | 0.792 | +0.25% | +0.53 | 0.019 | **fail**

- `Future link (Δ PageRank)` failed: effect, p_value, deflated_sharpe, factor_alpha, sign_consistency, wide_cohort.
- `Future link (expected PR)` failed: effect, p_value, deflated_sharpe, factor_alpha, wide_cohort.
- `Future link (Δ) − momentum` failed: effect, p_value, deflated_sharpe, factor_alpha, wide_cohort.
- `Future link (expected) − momentum` failed: effect, p_value, deflated_sharpe, factor_alpha, wide_cohort.

## Split detail

| Candidate | Split | Folds | Net CAGR | Net Sharpe | Net excess/mo | p1 | vs momentum/mo | p1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | development | 89 | +16.55% | +0.87 | +0.07% | 0.354 | +0.20% | 0.201 |
| Future link (Δ PageRank) | validation | 24 | +5.41% | +0.36 | +0.35% | 0.176 | -0.02% | 0.519 |
| Future link (Δ PageRank) | holdout | 33 | +21.07% | +1.54 | -0.13% | 0.666 | -1.03% | 0.822 |
| Future link (expected PR) | development | 89 | +19.43% | +1.19 | +0.22% | 0.075 | +0.35% | 0.052 |
| Future link (expected PR) | validation | 24 | +9.86% | +0.63 | +0.66% | 0.056 | +0.30% | 0.254 |
| Future link (expected PR) | holdout | 33 | +22.31% | +1.50 | -0.03% | 0.528 | -0.93% | 0.797 |
| Future link (Δ) − momentum | development | 89 | +14.59% | +0.82 | -0.09% | 0.721 | +0.04% | 0.419 |
| Future link (Δ) − momentum | validation | 24 | +6.42% | +0.41 | +0.43% | 0.122 | +0.06% | 0.421 |
| Future link (Δ) − momentum | holdout | 33 | +20.16% | +1.42 | -0.19% | 0.757 | -1.08% | 0.871 |
| Future link (expected) − momentum | development | 89 | +18.30% | +1.12 | +0.14% | 0.187 | +0.28% | 0.082 |
| Future link (expected) − momentum | validation | 24 | +7.88% | +0.52 | +0.51% | 0.109 | +0.15% | 0.359 |
| Future link (expected) − momentum | holdout | 33 | +23.58% | +1.68 | +0.05% | 0.458 | -0.85% | 0.788 |

## Factor-neutral alpha (holdout)

Factors: equal-weight market, momentum long-short, low-volatility long-short, low-downside long-short. Size and value are unavailable in this data contract.

| Candidate | Alpha/mo | t | R² | Rank |
|---|---:|---:|---:|---:|
| Future link (Δ PageRank) | +0.03% | +0.08 | 0.03 | 5 |
| Future link (expected PR) | -0.03% | -0.06 | 0.31 | 5 |
| Future link (Δ) − momentum | -0.10% | -0.28 | 0.02 | 5 |
| Future link (expected) − momentum | +0.25% | +0.53 | 0.28 | 5 |

## Multiple-testing ledger

71 historical trials are counted in the deflated-Sharpe null. The list is in `data/demo/experiment_log.json`; it is append-only.

Retrospective split, not a blind holdout: earlier reports inspected overlapping dates. Use this gate to reject weak candidates, never to promote one on its own. A passing candidate still requires a fresh prospective protocol.
