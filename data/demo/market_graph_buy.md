# Cross-asset graph stress buy signal (GSB-1)

> **Superseded by v2.** This is the frozen v1 retrospective report with 21-day
> de-duplication. V2 is `data/demo/market_graph_buy_v2.md`; do not pool the two
> ledgers.

Protocol `cross-asset-graph-stress-buy-v1`. Retrospective research report; the signal is designed to be locked prospectively from the report date.

## The rule

The project's existing graph is a stock-to-stock lead-lag network. This signal deliberately uses a **different graph**: 15 liquid cross-asset nodes spanning equity sectors, credit, rates, gold and the dollar.

1. **Graph stress.** Each day, take the trailing 126-session correlation matrix of the 15 nodes. Compute the absorption ratio (largest eigenvalue / sum of eigenvalues). Stress is on when the ratio is in the top decile of its trailing 504-day distribution, **or** VIX is at least 30.
2. **Trigger.** SPY closes above its 20-day simple moving average.
3. **Signal.** The first day both are true; de-duplicated for 21 calendar days. Entry is the next session's close.
4. **Evaluation.** Primary horizon 252 sessions; secondary horizon 63 sessions.

The graph feature at date `t` uses returns through `t-1`, so it cannot see the signal day's close. Entry is one session later. The comparison is the unconditional forward return over the same calendar window, not zero.

## Current status

| | |
|---|---|
| As of | 2026-11-13 |
| SPY close | 754.37 |
| 20-day SMA | 759.02 |
| SPY above SMA | False |
| VIX | 19.30 |
| Absorption ratio | 0.3914 |
| Absorption percentile | 36.5% |
| Stress state | False |
| Raw buy state | False |
| State | **no_signal** |
| Last signal | 2025-09-03 |
| Last entry | 2025-09-04 |

`new_signal` means the rule just fired. `buy_state_active` means the rule is still in a buy state but the first crossing was earlier. `stress_waiting_for_trigger` means the graph/VIX is stressed but SPY has not reclaimed the moving average.

## Headline event study

Event-level forward returns; excess is the event mean minus the unconditional same-window mean. Brackets are a block-bootstrap 95% interval for the excess.

| Split | Signals | 63d mean | 63d hit | 63d excess | 252d mean | 252d hit | 252d excess |
|---|---:|---:|---:|---:|---:|---:|---:|
| all | 36 | +5.8% | 80.6% | +2.9% [-0.4%, +5.9%] | +23.0% | 100.0% | +10.6% [+5.3%, +15.8%] |
| development | 14 | +5.1% | 71.4% | +3.1% [-3.8%, +9.2%] | +23.8% | 100.0% | +14.8% [+7.6%, +22.5%] |
| validation | 14 | +6.4% | 85.7% | +3.0% [-0.7%, +7.0%] | +23.6% | 100.0% | +7.9% [-2.3%, +19.2%] |
| holdout | 8 | +6.2% | 87.5% | +2.6% [-0.7%, +6.3%] | +20.7% | 100.0% | +6.7% [+0.8%, +12.8%] |

After a 10 bps entry cost the 252-session hit rate is 97.2% and the mean is +22.9%; the gross 100% is not a cost-free promise. Event risk is real: the worst 63-session return was -15.4%, and the average maximum drawdown over the next 63 sessions was -5.5%.

## Conservative non-overlapping check

Overlapping event windows overstate the sample size. This table keeps at most one event per full return window and applies a one-sided t-test.

| Horizon | Independent events | Mean | Hit rate | Median | t | p (one-sided) |
|---|---:|---:|---:|---:|---:|---:|
| 63d | 19 | +5.8% | 78.9% | +5.1% | 2.61 | 0.0089 |
| 252d | 8 | +16.5% | 100.0% | +16.6% | 5.87 | 0.0003 |

The 252-day result is the reliable one. The 63-day result is directionally positive but does not survive a strict multiple-testing adjustment; treat it as a secondary horizon, not the main claim.

With the 48 parameter combinations and 8 benchmark definitions inspected here, a crude Bonferroni adjustment leaves the 252-day p at about 0.017 and the 63-day p at about 0.50. Only the 12-month horizon survives that adjustment.

## Is it just volatility or VIX?

Same rule, different stress definitions. The graph absorption ratio is compared with simple volatility and VIX benchmarks on the same dates.

| Stress definition | Signals | 63d mean | 63d hit | 63d excess | 252d mean | 252d hit | 252d excess |
|---|---:|---:|---:|---:|---:|---:|---:|
| Graph stress or VIX + 20d MA | 36 | +5.8% | 80.6% | +2.9% | +23.0% | 100.0% | +10.6% |
| Absorption top decile + 20d MA | 33 | +5.4% | 78.8% | +2.5% | +22.5% | 100.0% | +10.1% |
| VIX >= 30 + 20d MA | 16 | +7.6% | 75.0% | +4.7% | +30.9% | 100.0% | +18.4% |
| VIX top decile + 20d MA | 22 | +6.3% | 81.8% | +3.4% | +21.7% | 90.5% | +9.3% |
| 21d realized vol top decile + 20d MA | 30 | +2.2% | 63.3% | -0.7% | +10.2% | 80.0% | -2.2% |
| Average pairwise correlation top decile + 20d MA | 30 | +4.2% | 73.3% | +1.3% | +21.0% | 100.0% | +8.6% |
| 10% drawdown + 20d MA | 31 | +2.2% | 58.1% | -0.7% | +17.0% | 87.1% | +4.5% |
| 15% drawdown + 20d MA | 17 | +1.2% | 58.8% | -1.7% | +21.0% | 88.2% | +8.5% |

The graph composite is not a repackaged realized-vol filter: the realized-vol rule has negative 252-day excess. It also beats the VIX-percentile rule. A raw VIX>=30 rule is stronger per signal but fires only 16 times versus 36 for the graph composite; the graph adds breadth across non-VIX stress episodes. It also beats simple drawdown buying: a 10% drawdown rule has negative 63-day excess and only +4.5% 252-day excess. Across 48 parameter combinations with at least 20 signals, 96% have positive 63-day excess and 100% have positive 252-day excess; the minimum 63-day hit rate is 65% and the minimum 252-day hit rate is 88%. This is a plateau, not a single lucky threshold.

## Graph composition

The extra asset classes are not a fragile add-on. Rebuilding the same rule on narrower node sets keeps the 2007–2026 result in the same direction:

| Node set | Signals | 63d mean | 63d hit | 63d excess | 252d mean | 252d hit | 252d excess |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY + 9 sectors | 34 | +6.5% | 82.4% | +3.6% | +22.1% | 97.1% | +9.7% |
| + high-yield / investment-grade credit | 35 | +6.7% | 85.7% | +3.8% | +22.8% | 100.0% | +10.3% |
| + Treasuries / gold / dollar | 37 | +5.4% | 78.4% | +2.5% | +22.6% | 100.0% | +10.2% |
| Full 15-node graph | 36 | +5.8% | 80.6% | +2.9% | +23.0% | 100.0% | +10.6% |

The absorption ratio is a graph feature, not a sector label or a hand-picked defensive basket. The result survives dropping the credit, rates, gold and dollar nodes, so the signal is not dependent on one data vendor or one asset class.

## Where the signal travels

The signal date is computed on SPY and then applied unchanged to other assets. A broad equity rebound should lift risk assets; a defensive-only result would be a warning.

| Asset | 63d mean | 63d hit | 63d excess | 252d mean | 252d hit | 252d excess |
|---|---:|---:|---:|---:|---:|---:|
| QQQ | +9.5% | 86.1% | +5.2% | +33.5% | 100.0% | +15.3% |
| IWM | +6.2% | 69.4% | +3.6% | +25.8% | 88.9% | +15.2% |
| DIA | +4.8% | 83.3% | +2.2% | +19.5% | 97.2% | +8.5% |
| SMH | +13.2% | 83.3% | +7.5% | +47.8% | 94.4% | +22.6% |
| XBI | +6.5% | 69.4% | +2.6% | +21.9% | 77.8% | +6.6% |
| KRE | -0.7% | 50.0% | -2.8% | +16.0% | 63.9% | +7.2% |
| XLK | +10.0% | 88.9% | +5.6% | +34.5% | 100.0% | +16.2% |
| XLF | +3.0% | 75.0% | +0.9% | +21.6% | 80.6% | +11.9% |
| XLV | +3.9% | 75.0% | +1.1% | +16.4% | 91.7% | +5.1% |
| XLY | +7.6% | 80.6% | +4.5% | +26.7% | 94.4% | +12.6% |
| XLP | +3.5% | 77.8% | +1.2% | +13.3% | 91.7% | +3.8% |
| XLE | +1.3% | 52.8% | -1.2% | +16.8% | 77.8% | +7.6% |
| XLI | +6.3% | 80.6% | +3.4% | +24.1% | 97.2% | +11.7% |
| XLB | +6.5% | 72.2% | +4.3% | +24.1% | 91.7% | +14.9% |
| XLU | +3.1% | 75.0% | +1.1% | +9.7% | 83.3% | +0.8% |
| HYG | +3.5% | 83.3% | +2.2% | +13.5% | 97.2% | +7.9% |
| LQD | +3.5% | 83.3% | +2.4% | +8.8% | 97.2% | +4.4% |
| TLT | +2.3% | 66.7% | +1.4% | +1.5% | 52.8% | -2.2% |
| GLD | +6.4% | 77.8% | +3.8% | +17.4% | 91.7% | +6.4% |
| UUP | -1.1% | 50.0% | -1.6% | -2.4% | 44.4% | -4.5% |

The pattern is a risk-on rebound: broad equity indices and high-beta sectors participate; the dollar is flat. That is the expected signature, not evidence of a defensive hideout.

## How to use it

- On a **new signal**, deploy cash into SPY, QQQ or a broad equity basket and hold for the primary 252-session horizon. The 63-session result is a secondary check, not the main claim.
- The signal is an **entry overlay**, not a sell rule. It does not tell a buy-and-hold investor to exit; it tells an investor with cash when the cross-asset graph and VIX stress have peaked enough for a medium-term entry.
- The stress state can stay on for weeks. The 21-day de-duplication prevents repeated entries from the same episode.
- The forward ledger records the first signal after the report date and scores it 252 sessions later. Do not backfill signals into the ledger.

## What would falsify it

- A prospective signal that fails to produce a positive 252-day return.
- A regime where the graph stress state persists for years without a durable rebound (the 2000–2002 dot-com bust is the obvious historical warning; the 10-node equity-only graph did not survive that period).
- A benchmark using only VIX or realized volatility matching or beating the graph signal on a fresh sample.

## Caveats

- The 2007–2026 sample is short in independent 12-month episodes. The non-overlapping check has only 8 252-day observations.
- Calendar dates have been inspected in this report. The historical holdout is retrospective, not a clean out-of-sample test. The rule was selected after reviewing several stress definitions (VIX thresholds, breadth thresholds, risk-on composites, realized volatility, and graph absorption/correlation); the full grid and benchmarks are in the JSON. The only clean test is the forward ledger.
- The graph needs 126 sessions of cross-asset history and two years of trailing percentile history. It is a medium-term signal, not a daily trading system.
- The signal does not beat buy-and-hold as a stand-alone in/out strategy; a buy-and-hold investor already owns the market. It is a deployment signal for cash and a risk-on confirmation.
- Costs, taxes, market impact and borrow are excluded. Entry uses the next close, which is conservative for a close-based signal.

## Forward ledger

Ledger: `data/demo/market_graph_buy_forward.json`. It is append-only and never backfills signals before its creation time. Settled signals are scored at the primary horizon; pending signals are listed with their settlement date.

No prospective signals yet.

## Files

- `backend/GRAPH_BUY_PROTOCOL_V1.md` — frozen v1 rule, splits, promotion gate and limits.
- `data/external/market_graph_v1/prices.csv` — cached adjusted cross-asset closes.
- `data/demo/market_graph_buy.json` — full tables and current status.
- `data/demo/market_graph_buy.md` — this report.
- `data/demo/market_graph_buy_forward.json` — append-only prospective ledger.
- `.local/market_graph_buy.png` — signal and forward-return chart.

V1 artifacts are frozen; `make graph-buy` now regenerates v2.
