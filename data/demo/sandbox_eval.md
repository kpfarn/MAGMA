# Future-link sandbox evaluation

Protocol `head-sandbox-v1`; generated 2026-11-09T16:02:45+00:00. Folds: 146 (2014-08-01 → 2026-09-11).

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
| Future link (Δ PageRank) | -1.39% | 0.948 | -0.76% | -1.98 | 0.000 | **fail**
| Future link (expected PR) | -0.67% | 0.747 | +0.16% | +0.44 | 0.068 | **fail**
| Future link (Δ) − momentum | -1.45% | 0.968 | -0.88% | -2.34 | 0.000 | **fail**
| Future link (expected) − momentum | -0.56% | 0.695 | +0.37% | +0.92 | 0.111 | **fail**

- `Future link (Δ PageRank)` failed: effect, p_value, deflated_sharpe, factor_alpha, sign_consistency, wide_cohort.
- `Future link (expected PR)` failed: effect, p_value, deflated_sharpe, factor_alpha, wide_cohort.
- `Future link (Δ) − momentum` failed: effect, p_value, deflated_sharpe, factor_alpha, sign_consistency, wide_cohort.
- `Future link (expected) − momentum` failed: effect, p_value, deflated_sharpe, factor_alpha, sign_consistency, wide_cohort.

## Split detail

| Candidate | Split | Folds | Net CAGR | Net Sharpe | Net excess/mo | p1 | vs momentum/mo | p1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Future link (Δ PageRank) | development | 89 | +16.78% | +0.88 | +0.08% | 0.329 | +0.22% | 0.160 |
| Future link (Δ PageRank) | validation | 24 | +4.54% | +0.32 | +0.27% | 0.242 | -0.09% | 0.546 |
| Future link (Δ PageRank) | holdout | 33 | +15.59% | +1.05 | -0.50% | 0.942 | -1.39% | 0.940 |
| Future link (expected PR) | development | 89 | +19.07% | +1.08 | +0.22% | 0.044 | +0.35% | 0.033 |
| Future link (expected PR) | validation | 24 | +6.37% | +0.41 | +0.42% | 0.152 | +0.06% | 0.455 |
| Future link (expected PR) | holdout | 33 | +26.13% | +1.76 | +0.23% | 0.236 | -0.67% | 0.747 |
| Future link (Δ) − momentum | development | 89 | +16.26% | +0.88 | +0.04% | 0.415 | +0.17% | 0.193 |
| Future link (Δ) − momentum | validation | 24 | +4.24% | +0.31 | +0.25% | 0.252 | -0.12% | 0.577 |
| Future link (Δ) − momentum | holdout | 33 | +14.67% | +0.96 | -0.56% | 0.957 | -1.45% | 0.964 |
| Future link (expected) − momentum | development | 89 | +17.90% | +1.02 | +0.14% | 0.142 | +0.27% | 0.081 |
| Future link (expected) − momentum | validation | 24 | +3.96% | +0.30 | +0.22% | 0.288 | -0.15% | 0.621 |
| Future link (expected) − momentum | holdout | 33 | +27.83% | +1.92 | +0.33% | 0.182 | -0.56% | 0.690 |

## Factor-neutral alpha (holdout)

Factors: equal-weight market, momentum long-short, low-volatility long-short, low-downside long-short. Size and value are unavailable in this data contract.

| Candidate | Alpha/mo | t | R² | Rank |
|---|---:|---:|---:|---:|
| Future link (Δ PageRank) | -0.76% | -1.98 | 0.08 | 5 |
| Future link (expected PR) | +0.16% | +0.44 | 0.20 | 5 |
| Future link (Δ) − momentum | -0.88% | -2.34 | 0.16 | 5 |
| Future link (expected) − momentum | +0.37% | +0.92 | 0.25 | 5 |

## Multiple-testing ledger

71 historical trials are counted in the deflated-Sharpe null. The list is in `data/demo/experiment_log.json`; it is append-only.

Retrospective split, not a blind holdout: earlier reports inspected overlapping dates. Use this gate to reject weak candidates, never to promote one on its own. A passing candidate still requires a fresh prospective protocol.
