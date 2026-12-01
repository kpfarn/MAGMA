# Timed PageRank spread pipeline (v1)

**Protocol:** `timed-pagerank-spread-v1`  
**Status:** training-free candidate; not a promotion  
**Implementation:** `backend/timed_stock_spread.py`  
**Report:** `data/demo/timed_stock_spread.md`  
**Forward ledger:** `data/demo/timed_stock_spread_forward.json`

## Process

At a GSB-2 signal (cross-asset stress is high and SPY reclaims its 20-day
average):

1. Take the point-in-time top 200 S&P names by trailing dollar volume.
2. Build the trailing 126-session lead-lag graph.
3. Compute PageRank on the current graph.
4. **Long the top 50, short the bottom 50**, equal-weight each leg.
5. Hold 126 sessions.
6. Append the exact long and short baskets to the forward ledger.

There is **no model training and no graph forecast**.

## Historical evidence

- 35 signals in six independent episodes.
- Mean spread **+2.00%** per 126 sessions; event t **3.30**.
- Long leg **+10.14%**; short leg **+8.14%**; SPY **+8.87%**.
- Episode mean **+1.40%**, episode t **2.67**, **83% of episodes positive**.
- Beta to SPY **0.09**.
- Net of 20 bps round trip **+1.60%**; 50 bps **+1.00%**.
- Splits: development **+2.09%**, validation **+2.29%**, holdout **+1.19%**.
- Versus the momentum spread: **+4.58%** per event (episode t `1.42`).

The long leg alone is only modestly above SPY; much of the spread comes from
the short leg underperforming. Without shorting, this is not a validated
long-only buy list.

## Statistical inference

- Independent unit: **6 stress episodes**, not 35 signals.
- Mean episode spread **+1.40%**; 95% episode-bootstrap interval
  **+0.45% to +2.29%**; one-sided t p **0.022**.
- Sign test: **5/6** episodes positive, p **0.109**.
- Placebo test that randomizes the PageRank ranking: p **0.085**.
- Rank IC: mean **+0.037**, t **2.97**, p **0.016**; permutation placebo
  p **0.009**.
- Within-event rank regression: **+0.24%** per 10 PageRank percentiles,
  event-cluster t **3.47** (p **0.0003**), episode-cluster t **3.46**
  (p **0.0003**).
- PageRank-vs-momentum horse race: PageRank **+0.23%** per 10 percentiles
  (event t **3.35**, p **0.0004**; episode t **4.42**), while momentum is
  **−0.26%** (event t **−0.88**, p **0.811**). PageRank survives the control;
  momentum does not add in this conditional sample.
- Eight long-short breadth/horizon cells were inspected; Bonferroni-adjusted
  bootstrap p **0.014**.
- Leave-one-episode-out mean range: **+1.10% to +1.73%**.
- Split caveat: development has 4 episodes, validation 1, holdout 1. The
  positive holdout is one episode, not independent confirmation.

**Statistically supported claim:** PageRank carries significant cross-sectional
information about 126-session returns (rank-IC placebo p `0.009`; within-event
rank regression p `0.0003` with episode-clustered errors).

**Not yet a validated trading claim:** the top/bottom-50 tail spread is only
suggestive (placebo p `0.085`; sign test p `0.109`). The forward ledger is the
clean test.

This is a market-neutral ranking diagnostic. The short leg is **not** assumed
implementable without borrow, locate and short-sale checks.

## Commands

```bash
make timed-spread        # full run: historical summary, long/short watchlists, ledger
make timed-spread-check  # fast ledger/current-state check
```

## Ledger

Stores signal date, entry date, 126-session settlement date, exact long and
short baskets, and settled leg/spread/SPY returns. It never backfills a signal
before its `created_at` timestamp.

## Guardrails

- PIT membership and trailing dollar-volume universe selection.
- Graph inputs use trailing 126-session log returns only.
- Entry is the next session's close.
- The historical holdout has been inspected; the ledger is the clean test.
- Short-leg implementation, borrow, taxes and market impact are not modeled.
- Research diagnostic, not investment advice.
