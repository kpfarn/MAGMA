# Future-link sandbox evaluation

Protocol `head-sandbox-v1`; generated 2026-11-09T14:27:03+00:00. Folds: 146 (2014-08-01 → 2026-09-11).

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
| Future link (Δ PageRank) | -1.32% | 0.919 | -0.55% | -1.52 | 0.000 | **fail**
| Future link (expected PR) | -0.79% | 0.780 | -0.10% | -0.30 | 0.031 | **fail**
| Future link (Δ) − momentum | -1.54% | 0.964 | -0.90% | -2.96 | 0.000 | **fail**
| Future link (expected) − momentum | -0.57% | 0.716 | +0.18% | +0.54 | 0.144 | **fail**

- `Future link (Δ PageRank)` failed: effect, p_value, deflated_sharpe, factor_alpha, sign_consistency, wide_cohort.
- `Future link (expected PR)` failed: effect, p_value, deflated_sharpe, factor_alpha, sign_consistency, wide_cohort.
- `Future link (Δ) − momentum` failed: effect, p_value, deflated_sharpe, factor_alpha, sign_consistency, wide_cohort.
- `Future link (expected) − momentum` failed: effect, p_value, deflated_sharpe, factor_alpha, sign_consistency, wide_cohort.

## Split detail

| Candidate | Split | Folds | Net CAGR | Net Sharpe | Net excess/mo | p1 | vs momentum/mo | p1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | development | 89 | +17.33% | +0.93 | +0.11% | 0.260 | +0.25% | 0.125 |
| Future link (Δ PageRank) | validation | 24 | +5.41% | +0.36 | +0.34% | 0.173 | -0.02% | 0.525 |
| Future link (Δ PageRank) | holdout | 33 | +16.82% | +1.20 | -0.43% | 0.923 | -1.32% | 0.912 |
| Future link (expected PR) | development | 89 | +19.78% | +1.04 | +0.29% | 0.027 | +0.42% | 0.025 |
| Future link (expected PR) | validation | 24 | +2.47% | +0.22 | +0.11% | 0.394 | -0.25% | 0.679 |
| Future link (expected PR) | holdout | 33 | +24.20% | +1.60 | +0.10% | 0.372 | -0.79% | 0.775 |
| Future link (Δ) − momentum | development | 89 | +16.42% | +0.91 | +0.04% | 0.403 | +0.17% | 0.191 |
| Future link (Δ) − momentum | validation | 24 | +5.60% | +0.38 | +0.36% | 0.164 | -0.01% | 0.516 |
| Future link (Δ) − momentum | holdout | 33 | +13.72% | +0.96 | -0.64% | 0.993 | -1.54% | 0.960 |
| Future link (expected) − momentum | development | 89 | +17.51% | +0.98 | +0.12% | 0.197 | +0.25% | 0.113 |
| Future link (expected) − momentum | validation | 24 | +3.59% | +0.27 | +0.20% | 0.312 | -0.17% | 0.606 |
| Future link (expected) − momentum | holdout | 33 | +27.66% | +1.92 | +0.32% | 0.127 | -0.57% | 0.713 |

## Factor-neutral alpha (holdout)

Factors: equal-weight market, momentum long-short, low-volatility long-short, low-downside long-short. Size and value are unavailable in this data contract.

| Candidate | Alpha/mo | t | R² | Rank |
|---|---:|---:|---:|---:|
| Future link (Δ PageRank) | -0.55% | -1.52 | 0.06 | 5 |
| Future link (expected PR) | -0.10% | -0.30 | 0.20 | 5 |
| Future link (Δ) − momentum | -0.90% | -2.96 | 0.08 | 5 |
| Future link (expected) − momentum | +0.18% | +0.54 | 0.19 | 5 |

## Multiple-testing ledger

71 historical trials are counted in the deflated-Sharpe null. The list is in `data/demo/experiment_log.json`; it is append-only.

Retrospective split, not a blind holdout: earlier reports inspected overlapping dates. Use this gate to reject weak candidates, never to promote one on its own. A passing candidate still requires a fresh prospective protocol.
