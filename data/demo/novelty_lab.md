# Novelty lab — stress/entry definitions beyond the absorption ratio

Protocol `novelty-lab-v1` · generated 2026-11-27T03:59:12+00:00 · data through 2026-11-26.

**Exploratory, pre-registered, and multiple-tested.** Every definition uses
the same 20-day MA reclaim and the next-close entry. The primary horizon is
252 sessions. The comparison is the same-sample GSB-2 and the unconditional
forward return. A 200-draw random/circular-shift placebo is shown.

## Headline

**No novel definition passes the full gate.** The best candidate is MST topology (57 signals, +6.1% 252d excess, hit 98%, excess t 1.59), but it does not clear every split or placebo.

## Longer history: does GSB-2 survive earlier data?

| Panel | Definition | Signals | 252d mean | 252d excess | Hit | Non-overlap excess t |
|---|---|---:|---:|---:|---:|---:|
| actual 15-node | graph+VIX | 62 | +22.0% | +9.6% | 100% | 1.38 |
| actual 15-node | absorption | 56 | +22.2% | +9.7% | 100% | 1.38 |
| actual 15-node | VIX>=30 | 31 | +27.7% | +15.3% | 100% | 1.24 |
| proxy 15-node | graph+VIX | 106 | +13.7% | +3.3% | 80% | 0.68 |
| proxy 15-node | absorption | 99 | +12.3% | +1.9% | 78% | 0.68 |
| proxy 15-node | VIX>=30 | 42 | +24.7% | +14.3% | 95% | 0.70 |
| equity-only 10-node | graph+VIX | 92 | +11.0% | +1.2% | 73% | 0.68 |
| equity-only 10-node | absorption | 81 | +9.0% | -0.8% | 69% | 1.03 |
| equity-only 10-node | VIX>=30 | 42 | +24.7% | +15.0% | 95% | 0.76 |
| long 5-node | graph+VIX | 146 | +17.3% | +5.0% | 87% | 1.07 |
| long 5-node | absorption | 112 | +15.0% | +2.7% | 86% | 1.28 |
| long 5-node | VIX>=30 | 51 | +24.5% | +12.3% | 94% | 0.68 |

## Test results

| Key | Test | Sample | Signals | 252d mean | 252d excess | Hit | Excess t | pre / dev / val / hold excess | random p | shift p | Base GSB | filter n | filter Δ | Verdict |
|---|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|
| ts | VIX term structure | 2006-07-17→2026-11-26 | 131 | +8.7% | -3.6% | 77% | -0.41 | -13.1% / -7.6% / -0.3% / +1.9% | 0.995 | 0.895 | +3.1% | 46 | -3.7% | fail |
| vrp | Volatility risk premium | 1993-01-29→2026-11-26 | 310 | +10.9% | -1.1% | 79% | 0.25 | +2.6% / -6.6% / +1.1% / -4.0% | 0.890 | 0.815 | +5.2% | 98 | +0.2% | fail |
| credit | Credit-equity lead | 1993-01-29→2026-11-26 | 132 | +13.8% | +1.8% | 83% | 0.58 | +4.9% / +1.2% / -2.4% / +2.8% | 0.150 | 0.205 | +5.2% | 64 | +1.6% | fail |
| stockbond | Stock-bond correlation | 1993-01-29→2026-11-26 | 77 | +12.9% | +0.9% | 88% | 0.15 | +1.5% / -0.1% / -4.0% / +2.7% | 0.285 | 0.390 | +5.2% | 26 | -7.1% | fail |
| curve | Yield-curve steepening | 1993-01-29→2026-11-25 | 25 | +15.0% | +3.0% | 76% | 0.82 | -1.7% / -19.3% / +36.9% / +7.4% | 0.150 | 0.290 | +5.2% | 10 | +4.4% | weak |
| dollar | Dollar reversal | 1993-01-29→2026-11-26 | 98 | +11.8% | -0.2% | 83% | 0.10 | +0.5% / +4.8% / +0.4% / -6.2% | 0.600 | 0.630 | +5.2% | 39 | +0.3% | fail |
| coppergold | Copper/gold reversal | 2000-08-30→2026-11-26 | 107 | +10.1% | -0.3% | 83% | -0.43 | +1.5% / -0.5% / +0.6% / -2.1% | 0.615 | 0.490 | +3.3% | 31 | -2.9% | fail |
| breadth | Sector breadth thrust | 1998-12-22→2026-11-26 | 60 | +3.1% | -6.6% | 72% | -0.74 | -7.7% / -17.4% / +1.4% / +1.2% | 1.000 | 0.780 | +6.3% | 18 | +4.5% | fail |
| overnight | Overnight reversal | 1993-01-29→2026-11-25 | 415 | +12.1% | +0.0% | 80% | -0.18 | +1.7% / -3.7% / -0.0% / -1.4% | 0.545 | 0.510 | +5.0% | 112 | -0.7% | fail |
| volume | Volume capitulation | 1993-01-29→2026-11-25 | 204 | +9.0% | -3.2% | 72% | -0.08 | -5.9% / -2.5% / +4.6% / +1.6% | 1.000 | 0.925 | +5.0% | 74 | +2.5% | fail |
| mst | MST topology | 2007-04-11→2026-11-26 | 57 | +18.6% | +6.1% | 98% | 1.59 | — / +9.9% / +1.1% / +6.0% | 0.005 | 0.130 | +9.6% | 27 | +0.6% | weak |
| entropy | Spectral entropy | 2007-04-11→2026-11-26 | 42 | +16.9% | +4.5% | 93% | 1.72 | — / +6.2% / -0.7% / +7.6% | 0.025 | 0.215 | +9.6% | 19 | +0.9% | weak |
| tail | Tail dependence | 2007-04-11→2026-11-26 | 38 | +17.8% | +5.4% | 100% | 0.45 | — / +5.3% / +7.9% / +3.3% | 0.020 | 0.130 | +9.6% | 19 | -0.9% | weak |
| te | Transfer entropy | 1993-01-29→2026-11-26 | 189 | +11.2% | -0.8% | 83% | 0.16 | -4.4% / -1.1% / +1.3% / +5.3% | 0.810 | 0.610 | +5.2% | 46 | -0.3% | fail |
| intl | International breadth | 2004-10-08→2026-11-26 | 34 | +1.2% | -11.0% | 65% | -1.16 | — / -23.1% / -4.6% / +1.0% | 1.000 | 0.970 | +3.2% | 6 | -11.6% | fail |

## Novelty audit: are the network tests independent of absorption?

| Feature | Level corr with absorption | 21d change corr | Signals | Overlap with GSB | GSB-only |
|---|---:|---:|---:|---:|---:|
| MST tree length | -0.91 | -0.88 | 82 | 11 | 51 |
| Eigenvalue entropy | -0.98 | -0.95 | 62 | 6 | 56 |
| Spectral gap | +0.98 | +0.94 | 61 | 8 | 54 |

Entropy and the spectral gap are almost a monotone transform of absorption (|r| ≈ 0.98); MST is close (|r| ≈ 0.91). Their *timing* differs because the release rule and the 21-day window differ, but they are not independent stress factors. Credit, stock-bond, curve, dollar, copper/gold, overnight, volume and tail dependence are the economically distinct tests.

## Complementarity: does a novel signal add breadth?

| Rule | Signals | 252d mean | 252d excess | Hit | Excess t |
|---|---:|---:|---:|---:|---:|
| GSB | 62 | +22.0% | +9.6% | 100% | 1.38 |
| MST | 57 | +18.6% | +6.1% | 98% | 1.59 |
| entropy | 42 | +16.9% | +4.5% | 93% | 1.72 |
| tail | 38 | +17.8% | +5.4% | 100% | 0.45 |
| GSB ∪ MST | 108 | +20.0% | +7.6% | 99% | 0.65 |
| GSB ∩ MST | 11 | +23.5% | +11.1% | 100% | 1.91 |
| GSB ∪ entropy | 98 | +19.7% | +7.3% | 97% | 1.41 |
| GSB ∩ entropy | 6 | +23.8% | +11.4% | 100% | 1.20 |
| GSB ∪ tail | 93 | +20.5% | +8.1% | 100% | 1.35 |
| GSB ∩ tail | 7 | +19.5% | +7.1% | 100% | 1.34 |

The union rows are the breadth trade-off: more deployment dates at a lower per-signal excess. The intersection rows are the quality trade-off: fewer, higher-conviction signals. Neither is a new factor.

## Deployment read (production 2007+ panel; hold SPY for 252 sessions, cash otherwise)

This is the way the signal is used: a cash-deployment overlay, not a stand-alone
strategy. The buy-hold column is the same-window SPY result.

| Key | Signals | Active share | Final $10k | CAGR | Sharpe | MaxDD | Buy-hold $10k |
|---|---:|---:|---:|---:|---:|---:|---:|
| **GSB-2 (baseline)** | 62 | 59% | $57,549 | +9.3% | 0.66 | -33.7% | $71,051 |
| mst | 57 | 59% | $61,777 | +9.7% | 0.70 | -33.7% | $71,051 |
| entropy | 42 | 56% | $60,781 | +9.6% | 0.72 | -33.7% | $71,051 |
| tail | 38 | 56% | $54,663 | +9.0% | 0.81 | -19.3% | $71,051 |

## Read

Two things stand out. First, the production 15-node GSB edge does not carry over cleanly to the longer proxy panels: 252d excess falls from +9.6% on the actual 2007+ ETFs to +3.3% on the 2000+ proxy 15-node panel and +1.2% on the 1999+ equity-only panel, while the simple VIX>=30 rule stays at +12% to +15%. That does not prove the graph is useless, but it does mean the graph is not where the durable per-signal edge lives; it adds breadth across non-VIX stress dates. Second, none of the 15 pre-registered definitions clears the full gate. The best novel candidates are topology/entropy/tail-dependence measures, and they are 2007+ only, do not beat GSB-2 on excess, and add breadth rather than a new factor. Do not pick the best row and call it validation: the sample is inspected, the pre-2007 panels are proxies, and 15 tests were run. A candidate is worth a forward ledger only if it clears the gate *and* has an economic mechanism distinct from VIX and the 20-day trend.

## Definitions

- **ts** — Fear is overpriced when VIX is above VIX3M; contango restoration marks the turn. *Data:* ^VIX3M from 2006. Rule: VIX/VIX3M falls out of its top decile.
- **vrp** — When implied vol is far above realized, a VRP collapse marks the turn. *Data:* VIX from 1990; SPY from 1993. Rule: VIX minus 21d realized vol falls out of its top decile.
- **credit** — High yield leads equities; HY outperformance after a scare confirms the bottom. *Data:* VWEHX from 1980 (HYG from 2007). Rule: HY outperforms equity after a bottom-decile credit scare.
- **stockbond** — Positive stock-bond correlation is a rates/inflation stress regime; rollover is relief. *Data:* VUSTX from 1986 (TLT from 2002). Rule: 63d stock-bond correlation leaves its top decile.
- **curve** — Steepening after a flat/inverted curve signals easing and recovery. *Data:* FRED T10Y2Y from 1976. Rule: 10y-2y steepens >20 bp after a flat/inverted curve.
- **dollar** — A dollar spike is global risk-off; a dollar reversal confirms risk-on. *Data:* DXY from 1980 (UUP from 2007). Rule: 21d dollar return turns negative after a top-decile spike.
- **coppergold** — Copper/gold is a growth impulse; its reversal confirms a growth scare is ending. *Data:* HG=F/GC=F from 2000. Rule: copper/gold 21d return turns positive after a bottom-decile scare.
- **breadth** — A breadth thrust after a washout marks a durable bottom. *Data:* 9 sector ETFs from 1999. Rule: sector breadth thrust >25pp after a bottom-decile washout.
- **overnight** — Overnight selling is panic; a positive overnight run marks capitulation. *Data:* SPY OHLC from 1993. Rule: 5d overnight return turns positive after a bottom-decile gap-down run.
- **volume** — Capitulation volume followed by a fade marks the bottom. *Data:* SPY volume from 1993. Rule: volume z-score fades below 0.5 after a capitulation spike.
- **mst** — Correlation-network compression and re-expansion is a stress cycle distinct from absorption. *Data:* 15-node full panel from 2007 (proxy from 2000). Rule: MST tree length rises after a bottom-decile compression.
- **entropy** — Diversification collapse and recovery is a nonlinear stress cycle. *Data:* 15-node full panel from 2007 (proxy from 2000). Rule: eigenvalue entropy rises after a bottom-decile collapse.
- **tail** — Systemic tail dependence spikes in stress; its rollover marks relief. *Data:* 15-node full panel from 2007 (proxy from 2000). Rule: down-day average correlation leaves its top decile.
- **te** — Directed information flow from macro assets to equities spikes in stress. *Data:* Proxy panel from 2000. Rule: macro->market transfer entropy leaves its top decile.
- **intl** — Global breadth thrust confirms a US bottom. *Data:* International ETFs from 2004. Rule: international breadth thrust >30pp after a washout.

## Caveats

- Pre-2007 panels use mutual-fund NAVs, index levels and futures as proxies;
  they are not the modern ETFs and can smooth or distort correlation structure.
- The 2007+ full-panel result is the production sample. The proxy extension is
  a robustness read, not a clean out-of-sample test.
- Overlapping events, multiple tests and an inspected sample mean the p-values
  are descriptive. The only clean test is the append-only forward ledger.
- This is research, not investment advice.
