# Cross-asset graph stress buy signal (GSB-2)

Protocol `cross-asset-graph-stress-buy-v2`. Retrospective research report; the signal is designed to be locked prospectively from the report date. This is a new protocol, not a re-parameterization of cross-asset-graph-stress-buy-v1.

## The rule

The project's existing graph is a stock-to-stock lead-lag network. This signal deliberately uses a **different graph**: 15 liquid cross-asset nodes spanning equity sectors, credit, rates, gold and the dollar.

1. **Graph stress.** Each day, take the trailing 126-session correlation matrix of the 15 nodes. Compute the absorption ratio (largest eigenvalue / sum of eigenvalues). Stress is on when the ratio is in the top decile of its trailing 504-day distribution, **or** VIX is at least 30.
2. **Trigger.** SPY closes above its 20-day simple moving average.
3. **Signal.** The first session of each new stress/trigger crossing. There is **no de-duplication** (`dedup_days = 0`), so a stress episode that flickers can generate multiple entries. Entry is the next session's close.
4. **Evaluation.** Primary horizon 252 sessions; secondary horizon 63 sessions.

Removing the 21-day rule is a deliberate change of use case. A 252-session hold means concurrent tranches overlap: the rule averages into a multi-week stress episode rather than timing a single entry or exit. Size overlapping tranches as one scaled position, not as independent bets.

The graph feature at date `t` uses returns through `t-1`, so it cannot see the signal day's close. Entry is one session later. The comparison is the unconditional forward return over the same calendar window, not zero.

## Current status

| | |
|---|---|
| As of | 2026-11-25 |
| SPY close | 716.70 |
| 20-day SMA | 740.33 |
| SPY above SMA | False |
| VIX | 28.29 |
| Absorption ratio | 0.3784 |
| Absorption percentile | 22.4% |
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
| all | 62 | +4.3% | 77.4% | +1.4% [-2.2%, +4.4%] | +22.0% | 100.0% | +9.6% [+6.0%, +13.1%] |
| development | 27 | +4.1% | 74.1% | +2.1% [-3.8%, +7.8%] | +23.1% | 100.0% | +14.1% [+8.8%, +19.9%] |
| validation | 23 | +3.4% | 73.9% | +0.0% [-5.2%, +5.2%] | +21.9% | 100.0% | +6.2% [-0.2%, +14.0%] |
| holdout | 12 | +6.2% | 91.7% | +2.6% [+0.1%, +5.3%] | +19.9% | 100.0% | +5.9% [+0.8%, +11.6%] |

After a 10 bps entry cost the 252-session hit rate is 98.4% and the mean is +21.9%; the gross 100% is not a cost-free promise. Event risk is real: the worst 63-session return was -19.5%, and the average maximum drawdown over the next 63 sessions was -7.3%.

## Conservative non-overlapping check

Overlapping event windows overstate the sample size. This table keeps at most one event per full return window and applies a one-sided t-test.

| Horizon | Independent events | Mean | Hit rate | Median | t | p (one-sided) |
|---|---:|---:|---:|---:|---:|---:|
| 63d | 20 | +5.1% | 80.0% | +5.3% | 2.73 | 0.0066 |
| 252d | 8 | +16.5% | 100.0% | +16.6% | 5.87 | 0.0003 |

The 252-day result is the reliable one. The 63-day result is directionally positive but does not survive a strict multiple-testing adjustment; treat it as a secondary horizon, not the main claim.

With the 48 parameter combinations and 8 benchmark definitions inspected here, a crude Bonferroni adjustment leaves the 252-day p at about 0.017 and the 63-day p at about 0.37. Only the 12-month horizon survives that adjustment.

## Is it just volatility or VIX?

Same rule, different stress definitions. The graph absorption ratio is compared with simple volatility and VIX benchmarks on the same dates.

| Stress definition | Signals | 63d mean | 63d hit | 63d excess | 252d mean | 252d hit | 252d excess |
|---|---:|---:|---:|---:|---:|---:|---:|
| Graph stress or VIX + 20d MA | 62 | +4.3% | 77.4% | +1.4% | +22.0% | 100.0% | +9.6% |
| Absorption top decile + 20d MA | 56 | +3.6% | 75.0% | +0.7% | +22.2% | 100.0% | +9.8% |
| VIX >= 30 + 20d MA | 31 | +6.5% | 80.6% | +3.6% | +27.7% | 100.0% | +15.2% |
| VIX top decile + 20d MA | 36 | +4.2% | 83.3% | +1.3% | +19.6% | 88.6% | +7.2% |
| 21d realized vol top decile + 20d MA | 50 | +1.5% | 64.0% | -1.4% | +9.3% | 82.0% | -3.2% |
| Average pairwise correlation top decile + 20d MA | 46 | +3.4% | 73.9% | +0.5% | +20.0% | 100.0% | +7.6% |
| 10% drawdown + 20d MA | 58 | +1.1% | 60.3% | -1.8% | +14.8% | 84.5% | +2.3% |
| 15% drawdown + 20d MA | 36 | +0.6% | 61.1% | -2.3% | +19.7% | 86.1% | +7.2% |

The graph composite is not a repackaged realized-vol filter: the realized-vol rule has negative 252-day excess. It also beats the VIX-percentile rule. A raw VIX>=30 rule is stronger per signal but fires only 31 times versus 62 for the graph composite; the graph adds breadth across non-VIX stress episodes. It also beats simple drawdown buying: a 10% drawdown rule has negative 63-day excess and only +2.3% 252-day excess. Across 48 parameter combinations with at least 20 signals, 92% have positive 63-day excess and 100% have positive 252-day excess; the minimum 63-day hit rate is 68% and the minimum 252-day hit rate is 85%. This is a plateau, not a single lucky threshold.

## Graph composition

The extra asset classes are not a fragile add-on. Rebuilding the same rule on narrower node sets keeps the 2007–2026 result in the same direction:

| Node set | Signals | 63d mean | 63d hit | 63d excess | 252d mean | 252d hit | 252d excess |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY + 9 sectors | 54 | +5.8% | 85.2% | +2.9% | +21.1% | 96.3% | +8.7% |
| + high-yield / investment-grade credit | 58 | +5.7% | 86.2% | +2.8% | +21.2% | 100.0% | +8.8% |
| + Treasuries / gold / dollar | 62 | +3.9% | 74.2% | +1.0% | +21.5% | 100.0% | +9.1% |
| Full 15-node graph | 62 | +4.3% | 77.4% | +1.4% | +22.0% | 100.0% | +9.6% |

The absorption ratio is a graph feature, not a sector label or a hand-picked defensive basket. The result survives dropping the credit, rates, gold and dollar nodes, so the signal is not dependent on one data vendor or one asset class.

## Where the signal travels

The signal date is computed on SPY and then applied unchanged to other assets. A broad equity rebound should lift risk assets; a defensive-only result would be a warning.

| Asset | 63d mean | 63d hit | 63d excess | 252d mean | 252d hit | 252d excess |
|---|---:|---:|---:|---:|---:|---:|
| QQQ | +7.6% | 79.0% | +3.4% | +33.2% | 100.0% | +15.0% |
| IWM | +4.1% | 67.7% | +1.6% | +25.6% | 90.3% | +14.9% |
| DIA | +3.3% | 79.0% | +0.7% | +18.8% | 98.4% | +7.8% |
| SMH | +11.2% | 80.6% | +5.6% | +46.7% | 96.8% | +21.5% |
| XBI | +6.7% | 74.2% | +2.9% | +26.4% | 79.0% | +11.1% |
| KRE | -2.1% | 53.2% | -4.3% | +15.3% | 71.0% | +6.5% |
| XLK | +8.1% | 82.3% | +3.7% | +33.6% | 100.0% | +15.3% |
| XLF | +1.5% | 71.0% | -0.5% | +19.4% | 87.1% | +9.8% |
| XLV | +3.8% | 72.6% | +1.1% | +16.7% | 91.9% | +5.4% |
| XLY | +5.7% | 74.2% | +2.6% | +27.0% | 96.8% | +13.0% |
| XLP | +2.3% | 72.6% | -0.0% | +13.0% | 91.9% | +3.5% |
| XLE | -0.5% | 51.6% | -3.0% | +13.9% | 75.8% | +4.6% |
| XLI | +3.7% | 75.8% | +0.8% | +22.5% | 98.4% | +10.1% |
| XLB | +4.7% | 67.7% | +2.4% | +22.6% | 95.2% | +13.4% |
| XLU | +1.6% | 72.6% | -0.4% | +8.5% | 80.6% | -0.4% |
| HYG | +3.0% | 79.0% | +1.7% | +14.0% | 98.4% | +8.5% |
| LQD | +3.5% | 80.6% | +2.4% | +9.3% | 98.4% | +4.9% |
| TLT | +3.7% | 74.2% | +2.8% | +2.5% | 59.7% | -1.2% |
| GLD | +6.3% | 74.2% | +3.7% | +18.2% | 90.3% | +7.2% |
| UUP | -0.6% | 54.8% | -1.1% | -2.0% | 45.2% | -4.1% |

The pattern is a risk-on rebound: broad equity indices and high-beta sectors participate; the dollar is flat. That is the expected signature, not evidence of a defensive hideout.

## How to use it

- On a **new signal**, deploy cash into SPY, QQQ or a broad equity basket and hold for the primary 252-session horizon. The 63-session result is a secondary check, not the main claim.
- The signal is an **entry overlay**, not a sell rule. It does not tell a buy-and-hold investor to exit; it tells an investor with cash when the cross-asset graph and VIX stress have peaked enough for a medium-term entry.
- The stress state can stay on for weeks. There is no de-duplication in this protocol: each fresh crossing inside one episode is a tranche. With a 12-month hold those tranches overlap, so this averages in during an episode and changes position sizing. Concurrent tranches are one position.
- The forward ledger is separate from the v1 ledger and records only signals after the v2 report date. Do not pool it with v1 results.

## Protocol change control

- `cross-asset-graph-stress-buy-v1` used a 21-calendar-day de-duplication window. Its report and prospective ledger are frozen and are not pooled with this report.
- `cross-asset-graph-stress-buy-v2` removes de-duplication. It has its own report (`data/demo/market_graph_buy_v2.md`) and its own append-only ledger (`data/demo/market_graph_buy_v2_forward.json`).
- A change to the node set, window, percentile, VIX threshold, MA window, de-duplication rule, or horizon is another new protocol and requires another new ledger.

## What would falsify it

- A prospective signal that fails to produce a positive 252-day return.
- A regime where the graph stress state persists for years without a durable rebound (the 2000–2002 dot-com bust is the obvious historical warning; the 10-node equity-only graph did not survive that period).
- A benchmark using only VIX or realized volatility matching or beating the graph signal on a fresh sample.

## Caveats

- The 2007–2026 sample is short in independent 12-month episodes. The non-overlapping check has only 8 252-day observations.
- Calendar dates have been inspected in this report. The historical holdout is retrospective, not a clean out-of-sample test. The rule was selected after reviewing several stress definitions (VIX thresholds, breadth thresholds, risk-on composites, realized volatility, and graph absorption/correlation); the full grid and benchmarks are in the JSON. The only clean test is the forward ledger.
- The graph needs 126 sessions of cross-asset history and two years of trailing percentile history. It is a medium-term signal, not a daily trading system.
- The signal does not beat buy-and-hold as a stand-alone in/out strategy; a buy-and-hold investor already owns the market. It is a deployment signal for cash and a risk-on confirmation.
- Without de-duplication, 252-session tranches overlap heavily during a stress episode. Event-level hit rates treat those tranches as separate observations when they are not independent; the non-overlapping check is the conservative read.
- The 63-session horizon remains weak in v2. It is diagnostic only; these are 12-month deployment decisions, not 3-month trades.
- Costs, taxes, market impact and borrow are excluded. Entry uses the next close, which is conservative for a close-based signal.

## Forward ledger

Ledger: `data/demo/market_graph_buy_v2_forward.json`. It is append-only and never backfills signals before its creation time. Settled signals are scored at the primary horizon; pending signals are listed with their settlement date.

No prospective signals yet.

## Files

- `backend/GRAPH_BUY_PROTOCOL_V2.md` — frozen v2 rule, splits, promotion gate and limits.
- `backend/GRAPH_BUY_PROTOCOL_V1.md` — frozen v1 rule retained for audit; never pool it with v2.
- `data/external/market_graph_v1/prices.csv` — cached adjusted cross-asset closes.
- `data/demo/market_graph_buy_v2.json` — full tables and current status.
- `data/demo/market_graph_buy_v2.md` — this report.
- `data/demo/market_graph_buy_v2_forward.json` — append-only prospective ledger for v2.
- `.local/market_graph_buy_v2.png` — signal and forward-return chart.

Regenerate with `make graph-buy`.
