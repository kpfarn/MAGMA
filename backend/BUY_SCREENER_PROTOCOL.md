# Timed buy screener protocol (v1)

**Protocol:** `timed-buy-screener-v2`  
**Status:** research screener; timing leg validated retrospectively, stock lists are candidates  
**Implementation:** `backend/buy_screener.py`  
**Report:** `data/demo/buy_screener.md`  
**Forward ledger:** `data/demo/buy_screener_forward_v2.json`  
**Secondary ledger:** `data/demo/buy_screener_secondary_forward_v2.json`

### Protocol versioning

The v1 report explored a 63-session/top-15 rebound list and recorded **zero
prospective signals** before the method changed. The final h84/top-10 list,
the above-20-day-average confirmation, and the secondary VIX-25 timing are a
new protocol (`v2`) with fresh ledgers. Do not pool v1 and v2 results.

## Hypothesis

A screener should answer two separate questions, and the two answers have
different evidence:

1. **When is it a good time to deploy cash?** The cross-asset graph stress rule
   (GSB-2) fires when the 15-node cross-asset graph is in its top stress decile
   (or VIX is at least 30) and SPY has reclaimed its 20-day moving average. This
   is the strongest retrospective signal in the project.
2. **What should be bought at that point in time?** A point-in-time stock
   ranking is layered on top. The stock ranking is a *candidate expression* of
   the timing signal, not an independently validated alpha model.

The screener does not claim that the combined basket beats buy-and-hold. It is
an entry overlay for an investor who already holds cash and wants a rule-based
medium-term deployment plus a ranked stock list at the moment of deployment.

## Frozen inputs

| Item | Value |
|---|---|
| Timing | GSB-2 (`backend/GRAPH_BUY_PROTOCOL_V2.md`), no de-duplication |
| Stock universe | Point-in-time S&P 500 members, top 200 by trailing 126-session dollar volume |
| Graph window | 126 sessions of log returns |
| Graph rule | `max_lag=3`, `top_k=3`, `margin=0.05`, `min_t=2.5`, residualized |
| Beta window | 252 sessions of log returns vs SPY |
| Tactical horizon | 21 sessions |
| Deployment horizon | 252 sessions |
| Costs | 10 and 25 bps per side (20 and 50 bps round trip) |
| Delisting | Total-loss-on-death panel |
| Splits | Development 2014-08-01 → 2021-12-31; validation 2022-01-01 → 2023-12-31; holdout 2024-01-01 → 2026-12-31 |

## Selection modes

| Mode | Construction | Hold | Role |
|---|---|---|---|
| `rebound` | Top 10 by the equal-weight rank blend of 84-session reversal and 84-session drawdown from the high, restricted to names above their 20-day average | 21 | Tactical default |
| `balanced` | Top 20 by trailing lead-lag PageRank | 21/252 | Graph ranking |
| `barbell` | 50% PageRank + 50% high-beta, equal-weight within each leg | 252 | Deployment default |
| `risk_on` | Top 20 by trailing beta to SPY | 252 | Aggressive deployment |

The `rebound` list is deliberately not a 252-session deployment list. Its
63- and 252-session holdout legs are weaker; the tactical claim is 21 sessions.
The `barbell` and `risk_on` lists are beta expressions for the 12-month cash
deployment; `risk_on` is not stock-picking alpha.

## How the rebound score was selected

The timing rule was fixed. A battery of event-conditional stock scores was
evaluated on development + validation at every GSB-2 signal:

- 63/126-session reversal, 21-session reversal;
- 63/252-session drawdown from the high;
- beta, 6-1 momentum, 12-1 momentum, residual momentum, relative strength;
- volatility, liquidity, volume surge, SEC annual quality, PageRank;
- fixed equal-rank blends of the above.

The strongest and most coherent family was **reversal/drawdown**: at a stress
bottom, the names that fell most and sit furthest below their recent high
rebound most. A lookback scan over 21/42/63/84/126 sessions selected **84
sessions**; the final score had a mean rank IC of `+0.148` (event t `4.06`),
versus `+0.033` for the 126-session PageRank and `+0.067` for beta.

The effect is **event-conditional**, not a permanent factor. Across all
month-end dates the 63-session reversal IC is about `+0.02`; at the GSB-2 signal
dates it is `+0.11` to `+0.12`. The timing signal is doing real work: it
identifies when the reversal trade pays.

Two construction choices followed from the validation:

1. Require the price to be above its 20-day average, i.e. the bounce has
   started. This avoids buying names still in free fall and raises the
   individual-name hit rate from about 55% to about 63% versus equal-weight
   (66% versus SPY).
2. Hold 10 names instead of 15 or 20. The concentrated top 10 had the best
   return and per-name hit rate (`+2.7%` versus equal-weight, 63%/66% name
   hit) with a `−22%` worst 21-session drawdown; the 15- and 20-name versions
   were smoother but weaker.

Validation checks:

- **Leave-one-episode-out:** reversal IC stays between `+0.13` and `+0.19` and
  top-10 excess stays between `+1.9%` and `+3.0%`; no single episode drives it.
- **Beta double sort:** reversal IC is positive in every beta quintile
  (`+0.02` to `+0.14`), so it is not just a beta proxy.
- **Sector concentration:** using trailing sector-ETF ridge exposures (not
  current GICS labels), the basket averages about 6–7 distinct dominant sectors
  and a largest-sector share of about 35%.
- **Holdout:** positive at 21 sessions in development, validation and holdout
  (`+3.81%`, `+4.42%`, `+1.18%` versus SPY), but the holdout is not a blind
  test. The holdout per-name hit is 56% versus equal-weight and 54% versus SPY.

### Novel attempts that did not beat the simple rebound

- **Longer PageRank windows:** 252-session PageRank IC `+0.035` versus `+0.033`
  for 126 sessions; 63 and 21 sessions were weaker, and a 63/126/252 blend was
  `+0.029`. The lead-lag graph remains a weak stock signal at these events.
- **Leader-rebound propagation:** weighting each stock's leaders' 5- or
  21-session returns had IC about `+0.01`; adding it to the rebound score made
  the score worse. The graph did not propagate the rebound cleanly.
- **Sector ETF momentum:** negative IC (`-0.11` weighted, `-0.06` best sector).
- **Sector-neutral and residual reversal:** lower IC and lower top-10 excess
  than the absolute reversal score.
- **Multi-window PageRank blends:** no improvement over the single 126- or
  252-session graph.

## Evaluation

For every GSB-2 signal since 2014-08-01:

- build the point-in-time universe and each basket using only trailing data;
- enter at the next session's close;
- hold 21, 63, and 252 sessions;
- compare with SPY and with the point-in-time equal-weight universe;
- compute basket volatility, maximum drawdown, and average ex-ante beta;
- compute the unweighted fraction of individual names that beat equal-weight
  and SPY;
- cluster signals separated by more than 120 calendar days into episodes and
  report the episode-level mean and t-stat.

The timing leg's own evidence is taken from the frozen GSB-2 v2 report:
252-session mean `+22.0%`, 100% gross hit, `+9.6%` excess over the unconditional
same-window return, 8 non-overlapping events, one-sided t `5.87`. The
63-session horizon is a secondary check and is weaker.

## Decision rule

- **Timing:** the 252-session GSB-2 result is the claim. Do not present the
  21- or 63-session result as the validated horizon.
- **Rebound:** promote only if the 21-session excess is positive across
  development, validation and holdout and the individual-name hit rate is
  above the equal-weight coin flip. The current run is 3/3 splits and about
  63%/66% name hit rates. It is a tactical 21-session overlay, not a 12-month
  list.
- **Balanced:** promote only if the selection leg versus equal-weight is
  positive across development, validation and holdout. It is not required to
  beat SPY.
- **Barbell:** the deployment default because it is the risk-balanced
  expression. It must remain positive versus SPY in all splits and horizons;
  the current run is 9/9 cells.
- **Risk-on:** never present as stock-picking alpha. It is a beta exposure.
  Report beta and drawdown next to the return.
- **Promotion:** no basket is promoted from this retrospective report. The
  append-only ledger is the clean test.

## Secondary timing: more entries

The number of independent GSB-2 stress episodes is structurally limited (6–7
in the 2014–2026 stock panel). A secondary timing mode relaxes only the VIX
alternative from 30 to 25, keeping the absorption-ratio top decile and the
20-day reclaim:

| Timing | Entries | Episodes | 21d ex SPY | 21d vs EW | Episode t | Holdout ex SPY |
|---|---:|---:|---:|---:|---:|---:|
| Primary GSB-2 (VIX 30) | 35 | 6 | +3.55% | +2.72% | +5.24 | +1.18% |
| Secondary (VIX 25) | 53 | 7 | +2.76% | +2.07% | +4.69 | +1.84% |
| Secondary, 21-day de-dup | 32 | 7 | +2.07% | — | +5.73 | — |

The secondary is more active and keeps a positive episode-clustered edge. It is
not the frozen primary claim and has its own ledger
(`buy_screener_secondary_forward_v2.json`).

What did not work:

- **10-day reclaim trigger:** 61 entries but episode-clustered excess `+2.6%`
  (t `1.68`); the extra entries are mostly overlapping tranches.
- **Classic pullback** (SPY above 200d MA, 5% below the 20d high, above the 5d
  MA): no edge; the cross-asset stress condition is doing the work.
- **Sector-level triggers:** thousands of entries and no edge (IC `+0.047`,
  excess `-0.18%`); a sector-specific stress/dedup design would be a separate
  project.
- **Fast MA10 with 21-day de-dup:** 31 entries but validation/holdout excess
  near zero; not recommended.

## Current read

| Mode | 21d ex SPY | 63d | 252d | Beta | Names > SPY @21d | Role |
|---|---:|---:|---:|---:|---:|---|
| `rebound` | +3.55% | +2.33% | +7.87% | 1.11 | 66% | tactical default |
| `balanced` | +1.59% | +1.05% | +2.05% | 1.00 | 56% | graph ranking |
| `barbell` | +2.20% | +2.66% | +18.17% | 1.37 | 55% | deployment default |
| `risk_on` | +2.81% | +4.28% | +34.29% | 1.73 | 55% | aggressive deployment |

Rebound splits at 21 sessions: development `+3.81%`, validation `+4.42%`,
holdout `+1.18%` versus SPY. Its 63-session holdout is `-2.40%` and its
252-session holdout is `-3.54%`, which is why it is not the deployment list.
The concentrated top-10 has a `−22%` worst 21-session drawdown.

The current state (2026-11-06) is `no_signal`: stress is off, SPY is below its
20-day average, and the last signal was 2025-09-03 (297 sessions earlier).
The lists are watchlists until a new signal fires. The current rebound list's
beta is 1.06 versus a historical event average of 1.11.

## Known limits

- The timing rule, graph ranking, beta ranking and the reversal score have all
  been inspected on the same history. The historical holdout is not a blind
  test.
- The rebound score was selected after inspecting development and validation
  across a battery of event-conditional scores. That is a researcher degree of
  freedom; the forward ledger is the clean test.
- Only six independent stress episodes exist in the 2014–2026 panel. The
  21-session outcomes overlap within episodes, so event-level t-stats overstate
  the sample.
- The sector check uses trailing return-based ETF exposures, not point-in-time
  GICS labels. It is a proxy for sector concentration, not a full
  sector-neutral construction.
- The 200-name universe is point-in-time by membership and liquidity; the
  sector labels shown in the UI are current, not point-in-time.
- The risk-on and barbell baskets are beta bets. A failed rebound or a regime
  change can produce a large loss; the current lists can be more extreme than
  their historical average beta.
- Costs, taxes, market impact and borrow are excluded beyond the modeled round
  trip.
- Research diagnostic, not investment advice.
