# Cross-asset graph stress buy protocol (v2)

**Protocol:** `cross-asset-graph-stress-buy-v2`  
**Status:** retrospective candidate; frozen for prospective evaluation; supersedes v1  
**Implementation:** `backend/market_graph.py`  
**Report:** `data/demo/market_graph_buy_v2.md`  
**Ledger:** `data/demo/market_graph_buy_v2_forward.json`  
**Predecessor:** `backend/GRAPH_BUY_PROTOCOL_V1.md` (frozen; do not pool)

## What changed from v1

V1 fired once per stress episode and suppressed further signals for 21 calendar
days. V2 removes that de-duplication. A stress episode that flickers through the
graph/VIX threshold and the 20-day moving-average trigger can therefore produce
several entries instead of one.

This is a deliberate change of use case, not a claim that v1 was wrong:

- The signal is a **cash-deployment overlay**, not an in/out timing system.
- With a 252-session hold, buying through a multi-week stress episode is
  **averaging in**. Concurrent tranches overlap by construction.
- Position sizing must treat overlapping tranches as **one scaled position**,
  not as independent bets. The event-level hit rate counts overlapping windows;
  the non-overlapping check remains the conservative read.

Removing the rule adds entries but not independent 12-month episodes. The
non-overlapping 252-session sample is unchanged at 8 events. The incremental
evidence is therefore about deployment path, not about a larger independent
sample.

## Why a different graph

The production graph is a stock-to-stock lead-lag network. It answers "who
leads whom" inside the S&P 500. It does not see credit, rates, the dollar, gold,
or the cross-asset correlation structure that drives market-wide risk appetite.

This protocol builds a second, independent graph:

| Group | Nodes |
|---|---|
| Equity | SPY, XLK, XLF, XLV, XLY, XLP, XLE, XLI, XLB, XLU |
| Credit | HYG, LQD |
| Rates / real assets / FX | TLT, GLD, UUP |

The graph feature is the **absorption ratio**: the share of the trailing
126-session correlation matrix's variance explained by its first principal
component. A high absorption ratio means one common factor is driving the
cross-asset panel; that is a systemic-stress state. Average pairwise correlation
is computed as a robustness alternative but is not the primary feature.

## Frozen rule

At each session close `t`:

1. Compute the trailing 126-session correlation matrix of the 15 nodes using
   log returns through `t-1`. Assign the graph feature to `t`. This is a
   one-session conservative lag: the signal cannot use the same close that it
   trades on.
2. Compute the absorption ratio's percentile in its trailing 504-session
   distribution (minimum 126 observations).
3. **Stress:** absorption percentile >= 90%, **or** VIX >= 30.
4. **Trigger:** SPY close > its 20-session simple moving average.
5. **Signal:** the first session of each new crossing where stress and trigger
   are both true. **No calendar-day de-duplication** (`dedup_days = 0`). Entry
   is the next session's close.
6. **Primary horizon:** 252 sessions. **Secondary horizon:** 63 sessions.

No lookback, weight, threshold, universe, or horizon is re-optimized inside the
evaluation. The 48-combination grid in the report is a robustness check, not a
selection step.

## Evaluation

| Split | Start | End | Use |
|---|---|---|---|
| Development | 2007-04-11 | 2014-12-31 | Design and first read |
| Validation | 2015-01-01 | 2020-12-31 | Robustness check |
| Holdout | 2021-01-01 | last cached date | Post-selection read |
| All | 2007-04-11 | last cached date | Headline |

Metrics:

- event-level forward return, hit rate, median, and mean;
- excess over the unconditional forward return over the same calendar window;
- block-bootstrap 95% interval for the excess;
- non-overlapping subsample (one event per full horizon) with a one-sided
  t-test;
- 48-combination threshold/MA grid;
- VIX-percentile, realized-vol, average-correlation, absorption-only, and raw
  VIX benchmarks;
- cross-market application to QQQ, IWM, DIA, SMH, XBI, KRE, sectors, credit,
  rates, gold, and the dollar.

## Current retrospective read

- **62 signals**, 2007-2026 (v1: 36).
- 252 sessions: mean **+22.0%**, hit rate **100%** gross / **98.4%** after
  10 bps entry cost; unconditional **+12.4%**; excess **+9.6%** (95% CI
  **+5.9% to +13.4%**). V1 excess was **+10.6%**.
- Non-overlapping 252-session subsample: **8 events**, mean **+16.5%**, hit
  **100%**, one-sided t **5.87**, p **0.0003**. This sample is unchanged from
  v1 because the 12-month hold dominates the de-duplication rule.
- 63 sessions: mean **+4.3%**, hit **77.4%**, excess **+1.4%** (95% CI
  **-2.2% to +4.6%**). Still weak and not robust after multiple-testing
  adjustment. These are 12-month deployment decisions, not 3-month trades.
- Crude Bonferroni over 48 grid combinations and 8 benchmarks: 252-day
  p ≈ **0.017**, 63-day p ≈ **0.37**.
- Across 48 grid combinations with at least 20 signals, **92%** have positive
  63-day excess and **100%** have positive 252-day excess; minimum hit rates
  are **68%** (63d) and **85%** (252d).

The 12-month horizon is the claim. The 3-month horizon is diagnostic only.

## Promotion and change control

1. The historical result is **not** a promotion. The holdout was inspected
   after the rule was chosen.
2. V2 is a **new protocol** because the de-duplication rule changed. It has a
   new report and a new append-only ledger. Do not pool v2 results with the v1
   report or the v1 prospective ledger.
3. The v2 ledger starts at its `created_at` timestamp. No signal before that
   timestamp may be backfilled.
4. A prospective signal is scored at 252 sessions after entry. At least
   **5 settled signals** are required before describing the rule as
   prospectively validated. With roughly 2–4 signals per year, that is a
   multi-year test.
5. Any further change to the node set, window, percentile, VIX threshold, MA
   window, de-duplication, or horizon is another new protocol and requires
   another new ledger.

## Known limits

- The cache starts in 2007. The dot-com bust is not covered by the cross-asset
  graph. A separate 1999-2006 extension of the equity-only graph was not
  robust, so the historical warning is real.
- Only 8 non-overlapping 252-session events exist in the retrospective sample.
  Removing de-duplication does not add independent episodes.
- Concurrent 252-session tranches overlap during a stress episode. Treat them
  as one scaled position; event-level hit rates are not independent trials.
- The signal is a medium-term **deployment signal for cash**, not a stand-alone
  in/out strategy. A buy-and-hold investor already owns the market.
- The 63-session horizon is weak. Do not reinterpret v2 as a short-horizon
  trading rule.
- Costs are 10 bps entry only; taxes, market impact, financing and shorting are
  excluded.
- The node set is current-liquid ETFs. It is not a point-in-time ETF universe,
  although all 15 funds have long continuous histories over the sample.

## Reproduce

```bash
make graph-buy
# or, from backend/:
../venv/bin/python market_graph.py --report
../venv/bin/python market_graph.py --asof 2026-11-13
../venv/bin/python market_graph.py --forward
```

Tests:

```bash
cd backend && ../venv/bin/python -m unittest test_market_graph -v
```
