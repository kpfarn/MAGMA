# Timed stock signal — GSB-2 + PageRank

Protocol `timed-pagerank-buy-v1` · generated 2026-11-23T20:10:41+00:00 · data through 2026-11-06.

**Status: candidate, not promoted.** This is a historical event study with an append-only forward ledger.

## Recipe

1. Wait for a GSB-2 signal (stress + SPY reclaims its 20-day average).
2. Take the point-in-time top 200 S&P names by trailing dollar volume.
3. Build the trailing 126-session lead-lag graph and compute PageRank.
4. Buy the top 20 PageRank names equal-weight at the next close.
5. Hold 21 sessions. Re-enter only on a new GSB-2 signal.

## Primary result (200-name universe, 21 sessions)

- 35 signals, 6 independent episodes.
- Top basket +3.2% vs SPY +1.6% and equal-weight +2.4%.
- Excess vs SPY **+1.59%/mo** (event t +3.06; episode t +1.95).
- Excess vs equal-weight **+0.76%/mo** (episode t +2.13).
- Episode bootstrap 95% interval vs SPY: +0.19% to +2.11%.
- Beta to SPY: 1.03. Net of 20 bps round trip: +1.39%/mo vs SPY.
- Splits vs SPY: development +1.78%, validation +2.38%, holdout -0.39%.
- Holdout detail: -0.39% vs SPY but +0.37% vs equal-weight.

## Gate

- FAIL: holdout_vs_spy_positive

## Verdict

- **Stock-selection leg vs equal-weight:** development +0.63%, validation +1.45%, holdout +0.37%; episode t +2.13.
- **Combined basket vs SPY:** holdout -0.39%; this is the failing leg.
- **Versus momentum:** +0.58% event-level, but episode t +0.46; the edge over a simple momentum basket is not established.
- Read: the PageRank ranking adds versus the average stock across all three splits, but the combined timing-plus-stock basket does not beat SPY in the five-signal 2025 holdout.

## All universes / horizons

| Universe | Hold | Events | Episodes | vs SPY | ep. t | vs EW | vs momentum |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 21 | 35 | 6 | +1.07% | +0.88 | +0.08% | +0.56% |
| 100 | 63 | 35 | 6 | +1.67% | +0.54 | +1.09% | +1.47% |
| 100 | 252 | 35 | 6 | +2.22% | -0.01 | -0.88% | +0.16% |
| 200 | 21 | 35 | 6 | +1.59% | +1.95 | +0.76% | +0.58% |
| 200 | 63 | 35 | 6 | +1.05% | +0.69 | +1.22% | -0.47% |
| 200 | 252 | 35 | 6 | +2.05% | +0.36 | +0.78% | -5.95% |

## Current state

- Market state: stress=False, above 20-day average=False.
- Active signal: False.
- Last signal: 2025-09-03.
- Last signal basket (expired): JNJ, ABT, LMT, TXN, CHTR, CMG, BKNG, ELV, JPM, ADSK, JCI, VRTX, QCOM, WDC, HWM, RTX, REGN, HON, ROST, PYPL.
- Next-signal watchlist (2026-11-06, not active): AEP, NOW, URI, BA, HLT, RDDT, ELV, SO, FTNT, BNY, AVGO, GLW, INTC, AMT, ORCL, CMCSA, VST, KLAC, CMI, BSX.
- Forward ledger: 0 recorded signals; starts at 2026-11-19T16:32:10+00:00.

## Caveats

- The market-timing rule and the stock signal are both retrospective; the historical holdout has been inspected.
- Signals cluster into only six independent episodes. Event-level t-stats overstate the sample.
- The 200-name/21-session cell was the strongest in the universe × horizon grid; its p-values are not corrected for that selection.
- The 2025 holdout is small and mixed; it does not validate the signal.
- This is a 21-session tactical basket, not a 12-month buy-and-hold recommendation.
- Use case: the first-month stock sleeve of the 12-month GSB-2 cash deployment.
- Costs are modeled as a round trip; taxes, market impact and borrow are excluded.
- Not investment advice.
