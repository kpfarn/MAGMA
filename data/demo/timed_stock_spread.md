# Timed PageRank long-short spread

Protocol `timed-pagerank-spread-v1` · generated 2026-11-19T23:06:07+00:00 · data through 2026-11-06.

**Status: training-free spread candidate; not a promotion.**

## Process

1. GSB-2 signal: stress + SPY reclaims its 20-day average.
2. Point-in-time top 200 S&P names by trailing dollar volume.
3. Trailing 126-session lead-lag PageRank on the current graph.
4. Long the top 50, short the bottom 50, equal-weight each leg.
5. Hold 126 sessions; record the exact long and short baskets in the ledger.

No model training and no graph forecast are used.

## Historical evidence

- 35 signals, 6 independent episodes.
- Long leg +10.14%; short leg +8.14%.
- Mean spread **+2.00%** per 126 sessions (event t +3.30).
- Episode mean **+1.40%**, episode t **+2.67**, 83% positive.
- Beta to SPY 0.09.
- Net of 20 bps round trip +1.60%; 50 bps +1.00%.
- Splits: development +2.09%, validation +2.29%, holdout +1.19%.
- Versus momentum spread +4.58% per event (event t +1.88; episode t +1.42).

The long leg alone returned +10.14% vs SPY +8.87%; much of the spread comes from the short leg underperforming. Without shorting, this is not a validated long-only buy list.

The spread is a market-neutral ranking diagnostic. The short leg is not assumed implementable without borrow/locate checks.

## Statistical inference (episode level)

- The independent unit is the stress episode, not the 35 signals. There are **6 episodes**.
- Mean episode spread **+1.40%**; 95% episode-bootstrap interval **+0.45% to +2.29%**; one-sided t p **0.022**.
- Sign test: **5/6** episodes positive, p **0.109**.
- Placebo test: randomizing the PageRank ranking within each event gives p **0.085**.
- Rank IC: mean **+0.037**, t **+2.97**, p **0.016**; permutation placebo p **0.009**.
- Within-event rank regression: **+0.24%** per 10 PageRank percentiles (event-cluster t **+3.47**, p **0.0003**; episode-cluster t **+3.46**, p **0.0003**).
- PageRank vs momentum horse race: PageRank **+0.23%** per 10 percentiles (event t **+3.35**, p **0.0004**; episode t **+4.42**), momentum **-0.26%** (event t **-0.88**, p **0.811**).
- Multiple testing: 8 long-short breadth/horizon cells; Bonferroni-adjusted bootstrap p **0.014**.
- Leave-one-episode-out mean range: **+1.10% to +1.73%**.
- Split caveat: development has 4 episodes, validation 1, holdout 1. The positive holdout is one episode.

Defensible claim: **PageRank carries statistically significant cross-sectional information** about 126-session returns (rank-IC placebo and within-event rank regression both clear 5%), and it survives the PageRank-versus-momentum horse race. The top/bottom-50 tail spread is only suggestive (placebo p above 5%). The holdout is one episode and is not independent confirmation. Treat the ranking result as the statistically supported claim and the tail spread as the implementation candidate.

## Current state

- Stress: **False** · SPY above 20-day average: **False**.
- Active signal: **False**.
- Last GSB-2 signal: **2025-09-03**.
- Conditional long basket (not active): AEP, NOW, URI, BA, HLT, RDDT, ELV, SO, FTNT, BNY, AVGO, GLW, INTC, AMT, ORCL, CMCSA, VST, KLAC, CMI, BSX, DUK, MPWR, DELL, NFLX, ON, WM, VRT, AKAM, ETN, GS, SMCI, APH, PLD, UAL, CAT, ADBE, MNST, PANW, DHR, TT, CMG, GOOG, CVS, NEM, EQIX, NTAP, CRM, BKNG, ROST, PLTR.
- Conditional short basket (not active): CDNS, VZ, AMD, WFC, PEP, T, ANET, MCD, TMO, ACN, TER, MRK, ADI, STX, WMT, LRCX, CRWD, BAC, FLEX, ABNB, BMY, BLK, MCK, FIX, FCX, CIEN, PFE, NEE, SNPS, AXP, PM, MCHP, SYK, ORLY, ICE, DAL, TRV, CCL, TGT, ECHO, ADP, FDX, HUM, OXY, ADSK, AON, MDLZ, EBAY, KEYS, EXPE.

## Forward ledger

Created `2026-11-19T20:10:21+00:00` · 0 recorded signals.

No signals since the ledger was created. This is the clean forward test.

## Guardrails

- No training and no forecast; only the current trailing graph.
- No signal is backfilled before the ledger creation timestamp.
- Entry is the next session's close; holding period is 126 sessions.
- The historical holdout has been inspected; the ledger is the clean test.
- Short-leg implementation, borrow, taxes and market impact are not modeled.
- Research diagnostic, not investment advice.
