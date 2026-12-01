# Timed stock signal protocol (v1)

**Protocol:** `timed-pagerank-buy-v1`  
**Status:** candidate for forward evaluation; not a validated buy list  
**Implementation:** `backend/timed_stock_signal.py`  
**Report:** `data/demo/timed_stock_signal.md`  
**Forward ledger:** `data/demo/timed_stock_signal_forward.json`

## Hypothesis

The cross-asset stress rule (GSB-2) times *when* to deploy cash. Conditional on
that timing signal, the stock lead-lag graph can add *what* to buy: the top
PageRank leaders should outperform the equal-weight universe and SPY over the
following month.

This is a paired hypothesis, not a new stock-picking model:

1. GSB-2 fires: stress is high and SPY reclaims its 20-day average.
2. Rank the point-in-time stock universe with the trailing lead-lag PageRank.
3. Buy the top 20 equal-weight at the next close.
4. Hold 21 sessions. Re-enter only on a new GSB-2 signal.

Use case: the 21-session basket is the **first-month stock sleeve** of the
12-month GSB-2 cash deployment. It is a tactical overlay, not a 12-month
buy-and-hold stock recommendation.

## Frozen inputs

| Item | Value |
|---|---|
| Market timing | GSB-2 signal dates from `market_graph.py` |
| Stock universe | Point-in-time S&P members, top 200 by trailing 126-session dollar volume |
| Robustness cohort | Top 100 by the same rule |
| Graph window | 126 sessions of log returns |
| Graph rule | `max_lag=3`, `top_k=3`, `margin=0.05`, `min_t=2.5`, residualized |
| Portfolio | Top 20 PageRank, equal weight |
| Entry | Next session after the signal |
| Holding period | 21 sessions (primary); 63 and 252 secondary |
| Costs | 10 and 25 bps per side, round trip |
| Delisting | Total-loss-on-death panel |

## Evaluation

Splits are the project convention:

| Split | Start | End |
|---|---|---|
| Development | 2014-08-01 | 2021-12-31 |
| Validation | 2022-01-01 | 2023-12-31 |
| Holdout | 2024-01-01 | 2026-12-31 |

Metrics:

- mean 21-session return of the top basket, SPY, equal-weight universe, and a
  126-day momentum top-20;
- excess return versus SPY and equal-weight;
- event-level paired t-stat;
- **episode-level** mean and t-stat, clustering signals separated by more than
  120 calendar days (the honest sample-size check);
- moving-block/episode bootstrap interval;
- beta to SPY;
- net excess after 10 and 25 bps per side.

## Promotion gate

A candidate is promoted only if all of the following hold:

1. development, validation and holdout excess versus SPY are positive;
2. episode-level t-stat versus SPY is above 1.645;
3. mean excess versus equal-weight is positive;
4. net excess after 10 bps per side is positive;
5. the 100-name cohort agrees in sign.

The current run fails the holdout check and is therefore **not promoted**.

The distinction matters: the **stock-selection leg** versus equal-weight is
positive in development, validation and holdout (`+0.63%`, `+1.45%`, `+0.37%`
per 21 sessions; episode t `2.13`). The **combined basket versus SPY** is
negative in the five-signal 2025 holdout (`−0.39%`). The ranking adds versus the
average stock; the combined timing-plus-stock basket does not yet beat SPY in
that small holdout.

## Longer-horizon recommendation

The 126-session proposal is **training-free** and lives in
`backend/TIMED_SPREAD_PIPELINE.md` / `make timed-spread`. At a GSB-2 signal it
ranks the current 200-name graph with PageRank, longs the top 50, shorts the
bottom 50, and holds 126 sessions.

Historical result: mean spread `+2.00%` per 126 sessions (event t `3.30`),
episode t `2.67`, 83% of episodes positive, beta `0.09`, net `+1.60%` after
20 bps. Splits are `+2.09%`, `+2.29%`, `+1.19%`. The ranking information is
statistically significant: mean rank IC `+0.037` (placebo p `0.009`) and a
within-event rank regression of `+0.24%` per 10 PageRank percentiles
(episode-clustered t `3.46`, p `0.0003`). The top/bottom-50 tail spread is only
suggestive (placebo p `0.085`). It is a market-neutral ranking diagnostic; the
short leg is not assumed implementable. Do not pool it with the 21-session
long-only candidate.

Use case: the first **6-month stock sleeve** of the 12-month GSB-2 deployment,
with SPY held for the remaining 6 months.

## Forward ledger

The ledger starts at its `created_at` timestamp. No signal before that time is
backfilled. New GSB-2 signals append the exact top-20 basket, entry date and
21-session settlement date. Settled signals are scored against SPY. The
historical holdout is already inspected; the ledger is the clean test.

## Known limits

- Only six independent stress episodes exist in the 2014–2026 panel.
- The 200-name/21-session cell was the strongest in the exploratory
  universe × horizon grid. Its event-level p-values are not corrected for that
  selection; the forward ledger is the clean test.
- The 2025 holdout has five signals and is mixed.
- The candidate is a 21-session tactical basket, not a 12-month buy-and-hold
  recommendation.
- The graph, timing rule and stock filter have all been inspected historically.
- Costs, taxes, market impact and borrow are excluded beyond the modeled round
  trip.
- Research diagnostic, not investment advice.
