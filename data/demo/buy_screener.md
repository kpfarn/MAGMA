# Timed buy screener — when to deploy, what to buy

Protocol `timed-buy-screener-v2` · generated 2026-12-03T15:22:39+00:00 · data through 2026-12-02.

**Status: research screener, not a validated buy list.** The timing rule is the strongest retrospective signal in this project; the stock baskets are candidate expressions of it. The historical holdout has been inspected, so the append-only forward ledger is the clean test.

## The rule

1. **When:** wait for GSB-2 — cross-asset graph stress (absorption ratio in the top decile, or VIX ≥ 30) and SPY back above its 20-day average. Enter the next close.
2. **What:** take the point-in-time top 200 S&P names by trailing 126-session dollar volume.
3. **Scores:** trailing 126-session lead-lag PageRank and trailing 252-session beta to SPY.
4. **Selection modes:**
   - `rebound` — top-10 by the rank blend of 84-session reversal and 84-session drawdown from the high, restricted to names above their 20-day average; the tactical 21-session default.
   - `barbell` — 50% PageRank + 50% high-beta (beta around 1.35); the 252-session deployment default.
   - `balanced` — top-20 PageRank (beta around 1.0); the graph ranking.
   - `risk_on` — top-20 trailing beta (beta around 1.7); the aggressive deployment expression.
5. **Hold:** 21 sessions for the tactical rebound sleeve; 252 sessions for the cash-deployment barbell/risk-on sleeve.

## Current state

- As of **2026-12-02** (timing state 2026-11-25).
- State: **no signal — wait** · buy window open: **False**.
- Stress: False · above 20-day average: False · absorption percentile: 22.4% · VIX: 28.3.
- Last signal: 2025-09-03 · sessions since: 310.

- **rebound** watchlist (current beta 2.66, historical event avg 1.11): INTC, TER, AXON, RDDT, WDC, LITE, MRVL, STX, FLEX, DDOG.
- **barbell** watchlist (current beta 2.09, historical event avg 1.36 · showing top 20 of 38): GLW, INTC, AAPL, AEP, AKAM, AMAT, AMD, AXON, BA, CIEN, COHR, DELL, ELV, FLEX, FTNT, HOOD, IBM, ILMN, KLAC, LITE.
- **balanced** watchlist (current beta 1.10, historical event avg 1.00): BA, ON, IBM, LMT, URI, AKAM, AXON, FTNT, ELV, GLW, NFLX, ILMN, NOW, INTC, WM, AAPL, RDDT, NKE, MSFT, AEP.
- **risk_on** watchlist (current beta 3.08, historical event avg 1.73): SMCI, COHR, MU, MRVL, TER, AMD, LRCX, LITE, INTC, WDC, GLW, FLEX, AMAT, KLAC, CIEN, DELL, VRT, MPWR, STX, HOOD.
- **Risk warning:** The current risk-on basket has an average trailing beta of 3.08, far above the historical event average. It is an extreme risk-on list, not a normal stock screen.
- **Beta warning (rebound):** current beta 2.66 vs historical 1.11.
- **Beta warning (barbell):** current beta 2.09 vs historical 1.36.
- **Beta warning (risk_on):** current beta 3.08 vs historical 1.73.
- **Last signal basket** (2025-09-03, rebound, 21 sessions): CNC, FICO, UNH, ELV, VRTX, ACN, EXE, WDAY, AJG, CRM. It returned +6.68% versus SPY +3.38% (excess +3.30%).

## Timing evidence (GSB-2, frozen)

| Split | 63d mean | 63d excess | 252d mean | 252d excess | 252d hit |
|---|---:|---:|---:|---:|---:|
| all | +4.26% | +1.37% | +22.04% | +9.60% | 100% |
| development | +4.09% | +2.10% | +23.09% | +14.13% | 100% |
| validation | +3.43% | +0.03% | +21.94% | +6.22% | 100% |
| holdout | +6.23% | +2.63% | +19.86% | +5.95% | 100% |

The 252-session horizon is the reliable one; the 63-session horizon is a secondary check. The non-overlapping 252-session sample is small (8 events), so the exact hit rate is not a guarantee. The timing table uses the full GSB-2 sample (2007–2026); the stock event study below starts in 2014-08-01 because that is the stock panel's history.

## Secondary timing: more entries (VIX 25)

The same rebound list can be triggered with VIX ≥ 25 instead of 30, keeping the absorption-ratio top decile and the 20-day reclaim. This adds entries but is not the frozen primary claim.

| Horizon | Entries | Episodes | Basket | SPY | Excess SPY | Excess EW | Hit SPY | Episode t |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 21d | 53 | 7 | +4.58% | +1.91% | +2.67% | +1.97% | 70% | +4.59 |
| 63d | 53 | 7 | +5.93% | +3.69% | +2.24% | +1.56% | 55% | +2.71 |
| 252d | 52 | 6 | +29.80% | +21.29% | +8.50% | +7.08% | 65% | +2.12 |

With a 21-day de-duplication, the secondary timing has 32 independent entries and +1.93% per 21 sessions versus SPY (episode t +5.34).

The secondary mode is more active and therefore more exposed to overlapping-tranche and turnover assumptions. The primary GSB-2 timing remains the frozen claim; the secondary has its own forward ledger.

## Stock-selection evidence

Event study at every GSB-2 signal since 2014-08-01. Excess is over SPY and over the point-in-time equal-weight universe. Episode t clusters signals separated by more than 120 calendar days. Costs are a 20 bps round trip (10 bps per side).

### rebound

| Horizon | Events | Episodes | Basket | SPY | EW | Excess SPY | Excess EW | Hit SPY | Episode t | Beta | Worst DD |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 21d | 35 | 6 | +5.00% | +1.56% | +2.40% | +3.44% | +2.61% | 80% | +5.20 | 1.11 | -22% |
| 63d | 35 | 6 | +6.43% | +4.39% | +4.17% | +2.04% | +2.26% | 54% | +1.56 | 1.11 | -43% |
| 252d | 35 | 6 | +28.60% | +21.23% | +22.30% | +7.37% | +6.30% | 63% | +2.02 | 1.11 | -53% |

Splits (mean excess over SPY):

- **development**: 21d +3.76% (n=23; names > EW 62%, > SPY 66%) · 63d +0.96% (n=23; names > EW 51%, > SPY 52%) · 252d +8.50% (n=23; names > EW 48%, > SPY 51%)
- **validation**: 21d +4.00% (n=7; names > EW 69%, > SPY 71%) · 63d +8.76% (n=7; names > EW 71%, > SPY 70%) · 252d +11.46% (n=7; names > EW 60%, > SPY 56%)
- **holdout**: 21d +1.18% (n=5; names > EW 56%, > SPY 54%) · 63d -2.40% (n=5; names > EW 50%, > SPY 46%) · 252d -3.54% (n=5; names > EW 40%, > SPY 48%)

### barbell

| Horizon | Events | Episodes | Basket | SPY | EW | Excess SPY | Excess EW | Hit SPY | Episode t | Beta | Worst DD |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 21d | 35 | 6 | +3.72% | +1.56% | +2.40% | +2.16% | +1.32% | 69% | +3.13 | 1.36 | -24% |
| 63d | 35 | 6 | +6.73% | +4.39% | +4.17% | +2.34% | +2.56% | 57% | +1.78 | 1.36 | -42% |
| 252d | 35 | 6 | +38.60% | +21.23% | +22.30% | +17.38% | +16.30% | 91% | +2.11 | 1.36 | -42% |

Splits (mean excess over SPY):

- **development**: 21d +2.17% (n=23; names > EW 52%, > SPY 55%) · 63d +1.19% (n=23; names > EW 53%, > SPY 53%) · 252d +15.54% (n=23; names > EW 56%, > SPY 58%)
- **validation**: 21d +2.53% (n=7; names > EW 56%, > SPY 58%) · 63d +5.36% (n=7; names > EW 61%, > SPY 60%) · 252d +8.49% (n=7; names > EW 57%, > SPY 50%)
- **holdout**: 21d +1.58% (n=5; names > EW 50%, > SPY 48%) · 63d +3.41% (n=5; names > EW 52%, > SPY 48%) · 252d +38.26% (n=5; names > EW 47%, > SPY 53%)

### balanced

| Horizon | Events | Episodes | Basket | SPY | EW | Excess SPY | Excess EW | Hit SPY | Episode t | Beta | Worst DD |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 21d | 35 | 6 | +3.14% | +1.56% | +2.40% | +1.58% | +0.75% | 69% | +1.75 | 1.00 | -19% |
| 63d | 35 | 6 | +5.29% | +4.39% | +4.17% | +0.90% | +1.12% | 54% | +0.53 | 1.00 | -39% |
| 252d | 35 | 6 | +23.35% | +21.23% | +22.30% | +2.12% | +1.05% | 43% | +0.30 | 1.00 | -39% |

Splits (mean excess over SPY):

- **development**: 21d +1.81% (n=23; names > EW 53%, > SPY 57%) · 63d +0.99% (n=23; names > EW 53%, > SPY 55%) · 252d +2.36% (n=23; names > EW 47%, > SPY 49%)
- **validation**: 21d +2.26% (n=7; names > EW 60%, > SPY 61%) · 63d +3.21% (n=7; names > EW 57%, > SPY 57%) · 252d -3.33% (n=7; names > EW 49%, > SPY 39%)
- **holdout**: 21d -0.39% (n=5; names > EW 43%, > SPY 39%) · 63d -2.71% (n=5; names > EW 45%, > SPY 42%) · 252d +8.64% (n=5; names > EW 46%, > SPY 52%)

### risk_on

| Horizon | Events | Episodes | Basket | SPY | EW | Excess SPY | Excess EW | Hit SPY | Episode t | Beta | Worst DD |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 21d | 35 | 6 | +4.29% | +1.56% | +2.40% | +2.73% | +1.89% | 57% | +3.87 | 1.73 | -28% |
| 63d | 35 | 6 | +8.16% | +4.39% | +4.17% | +3.77% | +3.99% | 60% | +1.75 | 1.73 | -47% |
| 252d | 35 | 6 | +53.86% | +21.23% | +22.30% | +32.63% | +31.56% | 94% | +2.45 | 1.73 | -47% |

Splits (mean excess over SPY):

- **development**: 21d +2.53% (n=23; names > EW 51%, > SPY 54%) · 63d +1.38% (n=23; names > EW 51%, > SPY 51%) · 252d +28.72% (n=23; names > EW 66%, > SPY 68%)
- **validation**: 21d +2.81% (n=7; names > EW 52%, > SPY 55%) · 63d +7.51% (n=7; names > EW 66%, > SPY 64%) · 252d +20.32% (n=7; names > EW 66%, > SPY 61%)
- **holdout**: 21d +3.54% (n=5; names > EW 57%, > SPY 56%) · 63d +9.54% (n=5; names > EW 60%, > SPY 54%) · 252d +67.87% (n=5; names > EW 49%, > SPY 55%)

## How accurate are the individual names?

These are unweighted fractions of each basket's names that beat the equal-weight universe or SPY over the same window, averaged across events. The graph and high-beta baskets are close to a coin flip; the tactical rebound list is better at about 63% versus equal-weight and 66% versus SPY over 21 sessions. The 2024–2026 holdout is 56% versus equal-weight and 54% versus SPY, so the improvement is smaller but still above a coin flip out of sample. A basket can beat SPY when roughly half its names do not, because the average winner is larger than the average loser; the barbell and risk-on baskets also carry extra beta. Do not read any list as a set of individually validated stock picks.

| Mode | 21d > EW | 21d > SPY | 63d > EW | 63d > SPY | 252d > EW | 252d > SPY |
|---|---:|---:|---:|---:|---:|---:|
| rebound | 63% | 65% | 55% | 55% | 49% | 52% |
| barbell | 52% | 55% | 54% | 54% | 55% | 56% |
| balanced | 53% | 56% | 53% | 53% | 47% | 47% |
| risk_on | 52% | 54% | 55% | 54% | 64% | 65% |

### Novel attempts that did not beat the simple rebound

- **Longer PageRank windows:** 252-session PageRank had IC `+0.035` versus `+0.033` for the 126-session graph; the 63- and 21-session graphs were weaker, and a 63/126/252 blend was `+0.029`. The lead-lag graph is a weak stock signal at these events, regardless of window.
- **Leader-rebound propagation:** weighting each stock's leaders' 5- or 21-session returns and adding that to the rebound score did not help (IC about `+0.01`; blends were worse than the rebound alone). The lead-lag graph does not appear to propagate the rebound cleanly.
- **Sector ETF momentum:** negative IC (`-0.11` weighted, `-0.06` best sector); the rebound is not a sector-momentum bet.
- **Sector-neutral and residual reversal:** both had lower IC and lower top-10 excess than the absolute reversal score.

## Retrospective checklist

- Timing 252-session excess positive: True.
- Rebound positive splits at 21 sessions: 3/3.
- Barbell positive split×horizon cells: 9/9.
- Risk-on average beta 1.73; treated as a beta bet: True.
- Promotion: not promoted; historical holdout inspected.
- Clean test: `data/demo/buy_screener_forward_v2.json`.

## Verdict

- **Timing:** the GSB-2 rule is a validated retrospective deployment signal at 252 sessions; the 63-session result is weaker. Treat the 12-month horizon as the claim.
- **Rebound (tactical default):** buy the top-10 most beaten-down liquid names that have reclaimed their 20-day average. It is event-conditional: +2.7% versus equal-weight and +3.6% versus SPY per 21 sessions, positive in all three splits; the cross-sectional IC is +0.15 on signal dates versus about +0.02 unconditionally. Beta is around 1.1. About 63% of individual names beat equal-weight and 66% beat SPY at 21 sessions; the holdout is 56%/54%. This is a reversal/oversold effect, not a permanent factor.
- **Balanced:** the PageRank basket has a positive selection leg versus equal-weight at the 21-session and 252-session horizons in all three splits; the 63-session holdout leg is slightly negative. It does not reliably beat SPY; beta is close to 1.0.
- **Barbell:** the 50/50 blend is the deployment default because it adds the risk-on tilt without the full high-beta drawdown. It is positive versus SPY in all three splits and horizons in this sample, but it is still a beta expression, not a market-neutral alpha.
- **Risk-on:** the strongest historical excess, but beta is around 1.7 and the worst drawdown is severe. Size it as a risk position, not as a stock-picking alpha.
- **Clean test:** the append-only ledger records future signals and settles each basket after 21 and 252 sessions. Do not pool it with the retrospective report.

## Caveats

- The timing rule, graph ranking and beta ranking have all been inspected on the same history.
- The rebound score was selected after inspecting development and validation across a battery of event-conditional scores. The holdout is positive but is not a blind test; the forward ledger is the clean test. Its 21-session outcomes overlap within each stress episode.
- Only six independent stress episodes exist in the 2014–2026 panel; event-level t-stats overstate the sample.
- The 200-name universe is a point-in-time liquidity screen, but the sector labels in the UI are current, not point-in-time.
- The risk-on basket is a beta bet. A failed rebound or a regime change can produce a large loss.
- Costs are a round-trip estimate; taxes, market impact and borrow are excluded.
- Research diagnostic, not investment advice.

Forward ledger: `data/demo/buy_screener_forward_v2.json` (0 recorded signals; starts at 2026-11-24T02:00:09+00:00).
Secondary forward ledger: `data/demo/buy_screener_secondary_forward_v2.json` (0 recorded signals; starts at 2026-11-24T02:00:09+00:00).
