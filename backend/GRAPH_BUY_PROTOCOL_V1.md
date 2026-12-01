# Cross-asset graph stress buy protocol

> **Frozen v1, superseded.** This document describes
> `cross-asset-graph-stress-buy-v1` with its 21-calendar-day de-duplication.
> It is retained for audit only. Do not pool its results or prospective ledger
> with `cross-asset-graph-stress-buy-v2` (`GRAPH_BUY_PROTOCOL_V2.md`).

**Protocol:** `cross-asset-graph-stress-buy-v1`  
**Status:** retrospective candidate; frozen for prospective evaluation  
**Implementation:** `backend/market_graph.py`  
**Report:** `data/demo/market_graph_buy.md`  
**Ledger:** `data/demo/market_graph_buy_forward.json`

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
5. **Signal:** first session where stress and trigger are both true. Suppress
   further signals for 21 calendar days. Entry is the next session's close.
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

- 36 signals, 2007-2026.
- 252 sessions: mean **+23.0%**, hit rate **100%** gross / **97.2%** after
  10 bps entry cost; unconditional **+12.4%**; excess **+10.6%** (95% CI
  **+5.3% to +15.8%**).
- Non-overlapping 252-session subsample: **8 events**, mean **+16.5%**, hit
  **100%**, one-sided t **5.87**, p **0.0003**.
- 63 sessions: mean **+5.8%**, hit **80.6%**, excess **+2.9%** (95% CI
  **-0.4% to +5.9%**). Not robust after multiple-testing adjustment.
- Crude Bonferroni over 48 grid combinations and 6 benchmarks: 252-day
  p ≈ **0.017**, 63-day p ≈ **0.48**.

The 12-month horizon is the claim. The 3-month horizon is diagnostic only.

## Promotion and change control

1. The historical result is **not** a promotion. The holdout was inspected
   after the rule was chosen.
2. The append-only ledger starts at its `created_at` timestamp. No signal
   before that timestamp may be backfilled.
3. A prospective signal is scored at 252 sessions after entry. At least
   **5 settled signals** are required before describing the rule as
   prospectively validated. With roughly 2–4 signals per year, that is a
   multi-year test.
4. Any change to the node set, window, percentile, VIX threshold, MA window,
   de-duplication, or horizon is a new protocol and requires a new ledger.
5. Do not pool the prospective ledger with the retrospective report.

## Known limits

- The cache starts in 2007. The dot-com bust is not covered by the cross-asset
  graph. A separate 1999-2006 extension of the equity-only graph was not
  robust, so the historical warning is real.
- Only 8 non-overlapping 252-session events exist in the retrospective sample.
- The signal is a medium-term **deployment signal for cash**, not a stand-alone
  in/out strategy. A buy-and-hold investor already owns the market.
- Costs are 10 bps entry only; taxes, market impact, financing and shorting are
  excluded.
- The node set is current-liquid ETFs. It is not a point-in-time ETF universe,
  although all 15 funds have long continuous histories over the sample.

## Reproduce

This document is frozen. The current `market_graph.py` implements v2 and writes
v2 report/ledger paths, so `make graph-buy` does **not** reproduce v1. The v1
signal rule can still be checked by passing the old window explicitly for a
status read:

```bash
cd backend
../venv/bin/python market_graph.py --asof 2026-11-13 --dedup-days 21
```

The frozen v1 report (`data/demo/market_graph_buy.md`), JSON
(`data/demo/market_graph_buy.json`), and ledger
(`data/demo/market_graph_buy_forward.json`) are retained as artifacts. Do not
overwrite them, and do not pool them with v2.

Tests:

```bash
cd backend && ../venv/bin/python -m unittest test_market_graph -v
```
