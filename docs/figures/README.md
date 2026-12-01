# Poster figures — the promising signal

For the baseline research presentation (without the forward ledger), see
[`../baseline_presentation.md`](../baseline_presentation.md) and
`fig4_peer_gap.png`. Regenerate the latter with `make presentation-figures`.

The stock lead-lag PageRank graph is the research workbench; its return
evaluation is weak and mostly negative. These figures instead show the
**cross-asset graph stress buy signal (GSB-2)**, which the project README calls
the strongest medium-term buy signal found so far.

Magma branding on a **white background**: red and coral accents on white,
matching the portfolio app's palette while staying print-safe.
Regenerate with:

```bash
make poster-figures                                          # white Magma palette, 200 dpi
venv/bin/python backend/poster_figures.py --theme magma-dark # dark Magma variant
venv/bin/python backend/poster_figures.py --theme light      # original blue-grey light
venv/bin/python backend/poster_figures.py --theme dark       # original blue-grey dark
venv/bin/python backend/poster_figures.py --only concept
venv/bin/python backend/poster_figures.py --only method
venv/bin/python backend/poster_figures.py --only recommend
venv/bin/python backend/poster_figures.py --only equations
```

The white Magma theme uses a red/coral ramp: `#ffffff` background, `#c53030`
red, `#d64541` coral, and `#d97a72` light coral, with neutral grey for SPY.
Text is warm near-black. This is the print-safe version of the app's dark
Magma palette, which uses `#f05245` red and `#f46468` coral.

## What GSB-2 watches, in plain terms

GSB-2 is this project's name for a two-part rule ("graph stress buy", version
2); it is not a published index. It waits for two observable things.

1. **Are assets moving together?** Across 15 cross-asset ETFs/indices (10
   equity sectors, 2 credit, 3 rates/gold/dollar), compute the correlation
   matrix of daily log returns over the last 126 sessions. The **absorption
   ratio** is the first common factor's share of total variance:
   `AR = λ₁ / Σᵢ₌₁¹⁵ λᵢ`. Independent assets would give `1/15 = 6.7%`;
   the latest window gives about 39%. Stress is `AR` in the top 10% of its
   trailing two years (a percentile, not a fixed level). Method: Kritzman, Li,
   Page & Rigobon (2011), *Principal Components as a Measure of Systemic Risk*,
  *Journal of Portfolio Management*.
2. **Is fear high?** VIX is CBOE's 30-day expected S&P 500 volatility, computed
   from index-option prices and published by CBOE (not by this project).
   `VIX ≥ 30` is a common high-fear convention, not a CBOE rule. Stress is on if
   either measure fires.

**Trigger.** If stress is on **and** SPY closes back above its 20-day average
(the mean of the last 20 closes), buy at the next close and hold 252 sessions
(about 12 months). If no GSB-2 window is open, the trend rule holds SPY while
it is above its 200-day average (mean of the last 200 closes, read at the prior
close); otherwise hold cash. Both moving averages are standard, not novel.
GSB-2 is the project's combination; the frozen protocol is in
[`backend/GRAPH_BUY_PROTOCOL_V2.md`](../../backend/GRAPH_BUY_PROTOCOL_V2.md).

## Print size

Most figures are portrait; fig6, fig7 and fig8 are landscape:

- **fig0** is a 2×2 card grid (four cards), each card with its own axes at the
  same aspect ratio, so the icons stay round and the text has room.
- **fig6** is a landscape method menu (11.2 × 9.8 in).
- **fig7** is a compressed landscape lead-lag network (8.2 × 6.8 in): the
  network on the left, the worked example and settled sample stacked on the
  right.
- **fig8** is a plain equation sheet (11.0 × 8.8 in): five labelled equation blocks.
- **fig5** is a poster-sized decision flow (9.5 × 14.5 in). It shows the GSB-2
  timing check, the rebound event sleeve, and the gap-date choice between peer
  and risk-adjusted momentum by trailing two-period return. The type is sized
  for a poster, not for a narrow column.
- **fig1, fig2 and fig3** stack their panels vertically (the network, then the
  stress and trigger lines; the growth chart, then the split bars; the histogram,
  then the event bars).
- **fig2** is text-light (6.4 × 10.0 in): a growth-of-$10,000 line chart,
  final-value callouts, and a calendar-year return panel comparing the sleeve
  switch with SPY. It uses the average of five non-overlapping weekly offsets
  so the callouts match the comparison table rather than a single lucky offset.

The figures are exported at 600 dpi; no text is smaller than 10.5 pt at the
drawn size, and that floor is enforced when each figure is saved. Change
`POSTER_WIDTH`, `MIN_FONT` and `OUTPUT_DPI` in `backend/poster_figures.py` to
adjust.

## 0. `fig0_method.png` — how peer momentum is built

A four-card visual of the gap sleeve:

1. **Universe and window.** Point-in-time top-200 by dollar volume; 126
   sessions of daily returns. Only leader down days are used.
2. **Downside lead-lag graph.** Directed edges from a leader's down-day return
   to the follower's next 1–3 session return. Residualized returns, `t > 2.5`,
   top-3 outgoing edges per follower.
3. **Score.** Each stock gets the leader-weighted average of its leaders'
   21-session returns:
   `score_j = Σ w_ij r21_i / Σ w_ij`.
4. **Portfolio.** Equal-weight top-10, rebalanced weekly, held 21 sessions,
   20 bps round trip. This is the gap sleeve only; GSB-2 events use the rebound
   sleeve.

The figure uses a real example from 2026-11-24, exported by
`backend/peer_method_example.py` to `data/demo/peer_method_example.json`
(regenerate with `make peer-method-example`). The first card also shows the
actual down-day scatter for the strongest positive pair (PYPL down → AON next
day, r ≈ 0.60); the graph card shows three leader→follower pairs with their
lead weights. GSB-2 timing itself is explained by `fig1` and `fig5`; `fig0` no
longer repeats the cross-asset graph.

## 1. `fig1_method.png` — the rule, in three visuals

The figure tells a graph → stress → trigger story:

- **Panel 1 — one factor ties 15 assets together.** A factor graph of the
  15-node panel (SPY + 9 sector ETFs, HYG/LQD credit, TLT/GLD/UUP
  rates-real-assets-FX). Spoke width is the asset's loading on the first
  principal component; dashed spokes are negative loadings. The hub shows the
  first factor's share of variance (the absorption ratio, 39% on the latest
  window; 6.7% would mean the 15 assets were independent).
- **Panel 2 — stress: one factor takes over.** The absorption ratio's
  percentile against its trailing two years, with the 90th-percentile stress
  cut-off, stress episodes shaded, and all 62 buy signals marked. The dashed
  grey line is SPY drawdown on the right axis, on the same 2007–2026 timeline,
  so the 2008 crash is visible.
- **Panel 3 — trigger: price reclaims its average.** A 2020 close-up: SPY,
  its 20-day average, the stress episode, the first close back above the
  average (the buy), and the 252-session holding period.

The rule underneath the panels: absorption ratio ≥ 90th percentile of its past
two years (or VIX ≥ 30) **and** SPY closes above its 20-day average → buy the
next close, hold 252 sessions. 62 signals, 2007–2026.

## 2. `fig2_result.png` — How the Methods Perform on a Market Slice

Two panels. **This is an in-sample result**, not validation. The period is
2014-08 to 2026-10; cash earns 0%; round-trip cost is 20 bps. Panel A shows
the two switch allocations (risk-controlled and return-max) plus both SPY
benchmarks; the method baseline is kept in the table only.

- **How the Methods Perform on a Market Slice**: the risk-controlled switch, return-max switch, SPY daily and
  SPY same-grid, 2014–2026. The method baseline is omitted from the plot.
  - Risk-controlled switch: on gap dates, hold peer or the risk-adjusted momentum
    sleeve by the stronger trailing two-period return, with a **0.5% margin**
    and an **18% volatility target, no leverage**. GSB event dates still use
    rebound. **$78,973**, **+689.7% total**, +18.5%/yr, avg maxDD −21.0%,
    worst-offset −26.5%.
  - Return-max switch: the same 2-period rule with no margin and no vol target;
    **$106,475**, **+964.8% total**, +21.5%/yr, avg maxDD −26.3%,
    worst-offset −53.9%. The risk-controlled switch trades return for better Sharpe and a
    much shallower tail; the return-max switch is the return-maximizing in-sample
    allocation.
  - Verification (`data/demo/switch_verify.md`): all five weekly offsets are
    positive, 11 of 13 calendar years are positive, the stationary block
    bootstrap p-value is 0.000, and the deflated Sharpe is 0.996 against a 0.95
    gate. The loser placebo loses badly, and the rule also works on other
    sleeve pairs, so it is a general short-horizon sleeve-momentum effect rather
    than a peer-specific artifact. The remaining risk is execution: a
    one-period delay and 30–50 bps costs reduce the gain materially.
    The risk-controlled switch also passes the same Fama-French 5 + momentum regression:
    alpha **+8.5%/yr**, t **4.43**, market beta 0.82, value beta 0.20.
  - Without 2026 the risk-controlled switch is $78,636; without 2025–26 it is $78,011.
    The return-max switch is $102,604 / $99,637. The risk-controlled switch is less dependent on
    the late-period momentum run, but the cuts do not fix delay/cost sensitivity.
  - SPY daily buy-and-hold: **$48,572**, **+385.7% total**, +13.9%/yr.
  - SPY same-grid (five 21-session tranches, cash in gaps): **$37,831**,
    **+278.3% total**, +11.6%/yr. This is the like-for-like benchmark.
  - All curves start from $10,000 on 2014-08-01; the plotted month-end curve
    ends 2026-09-30, while the source period data runs through 2026-10-02.
  - The 2008 crisis is deliberately **not spliced into this line**: the stock
    panel starts in 2013. It is shown in `fig1` as SPY drawdown and a GFC
    annotation, not as switch performance.
- **B. Calendar-year net return**: SPY vs risk-controlled switch. The year-by-year
  profile is mixed; the switch is not a monotone improvement and remains
  exploratory, not a validated alpha.

The curves are the average of five non-overlapping weekly offsets, matching the
`peer_tertiary` comparison table. The historical comparison uses the cached
records through 2026-10-02; the forward ledger is separate.

## 2b. `fig4_peer_gap.png` — gap sleeve final $ and risk

Bar chart of final $10,000 values for GSB+cash, GSB+peer, the
risk-adjusted/sector-capped momentum sleeve, the risk-controlled switch, and SPY
buy-and-hold, plus average max drawdown for the four strategies. The method baseline (table only) is
**$71,156** with −29.4% average maxDD versus **$57,664** / −30.2% for peer;
the risk-controlled switch is **$78,973** / −21.0%. The worst-offset drawdown is −53.9%
for the method baseline, peer and the return-max switch, but −26.5% for
the risk-controlled switch. The return-max switch remains the research upper bound at $106,475 /
−26.3% average maxDD. Historical, not a forward test; the risk-controlled switch is a
research prospect. Controls and the full rule table are in
`data/demo/peer_tertiary.md`; the switch verification is in
`data/demo/switch_verify.md`.

## 3. `fig3_robustness.png` — not one lucky threshold

- **A. All 48 settings point the same way**: across stress percentile, VIX
  threshold and moving-average window, **48/48** settings have positive
  12-month excess, range **+1.9% to +10.9%**, median **+8.6%**. At 63 sessions,
  92% are positive.
- **B. One event per window**: the conservative non-overlapping read. 63
  sessions: **+5.1%** mean, 80% hit, 20 events, t 2.73. 252 sessions:
  **+16.5%** mean, 100% hit, 8 events, t 5.87, one-sided p 0.0003.

## 5. `fig5_recommendation_pipeline.png` — how each session is decided

A decision flow, not a return chart:

1. **Check 1 · GSB-2 timing.** Stress (absorption ratio in its top 10% of two
   years, or VIX ≥ 30) **and** SPY closes back above its 20-day average.
2. **YES · event sleeve.** Buy the rebound top-10: 84-session reversal plus
   84-session drawdown, above the 20-day average. Hold 21 sessions.
3. **NO · gap date.** Which of peer or risk-adjusted momentum had the stronger
   trailing **two-period** return? This is the sleeve-momentum switch and is a
   research prospect, not a forward-tested rule.
4. **Momentum sleeve.** Top-10 by 126-21 return divided by 63-session
   volatility, with a 252-session history requirement and **max two names per
   sector**. Weekly, 21-session hold.
5. **Peer sleeve.** Top-10 by downside lead-lag peer momentum. Weekly,
   21-session hold.

The bottom strip makes the honest comparison explicit: the **baseline** gap
sleeve is cash; peer momentum is the research extension; the sleeve-momentum
switch is the current research prospect. None is a validated alpha yet. The
prospective forward test is the next step. Live timing state remains in
`data/demo/market_graph_buy_v2.md` and `data/demo/lead_lag_peer_forward.md`.

## 6. `fig6_method_menu.png` — one engine, two switch allocations

A landscape poster visual comparing the no-leverage switch allocations; the method
baseline is kept in the table only:

- **Risk-controlled switch (0.5% margin + 18% vol target)** — the default, no leverage
- **Return-max switch (no margin or vol target)** — aggressive / research upper bound
- **SPY same-grid** and **SPY daily** — benchmarks

Panel A is the mean final value of $10,000 across the five weekly offsets.
Panel B is CAGR vs the **average** of the five per-offset max drawdowns.
Panel C is CAGR vs the **worst-offset** max drawdown. The risk-controlled switch is marked
as the default; the return-max switch is the highest-CAGR allocation in-sample.

The mean finals are $78,973 (risk-controlled switch), $106,475 (return-max switch)
and $37,831 (SPY same-grid); SPY daily buy-and-hold is $48,572. Average max
drawdowns are −21.0% and −26.3% for the two switch allocations; the
worst-offset drawdown is −53.9% for the return-max switch and −26.5% for the
risk-controlled switch. The risk-controlled switch has the best Sharpe (1.16 vs
1.06 for the return-max switch). All rows use the five-tranche grid, 20 bps
and no leverage; SPY daily is a continuous buy-and-hold benchmark, so its
drawdown is the full-period daily max rather than an offset average; it
appears in panel B only. Historical, not a forward test.

## 7. `fig7_lead_lag_architecture.png` — the lead-lag graph

A compressed 8.2 × 6.8 in circular network of the downside lead-lag graph
from the 2026-04-01 example snapshot, with the two support cards stacked on
the right so the figure stays narrower than the original 11 in layout:

- Nodes sit around a ring; blue nodes are leaders (out-strength ≥ in-strength)
  and orange nodes are followers.
- The worked example (MSFT → PYPL) keeps its role colors and gets a bold
  outline; it is not a separate color.
- Arrows point leader → follower; width is the down-day lead weight.
- Node size is in + out strength.

The left card gives the concrete connection: **MSFT down day → PYPL next
day**, lead weight **0.64**, **68** down-day pairs, MSFT 21d **−8.9%**, PYPL
21d **−3.5%**. The right card is a settled sample with the model score and
known actual 21-session return for the top picks (UBER, WDC, GEV, V); the
top-10 recommendations returned **+11.3%** (7/10 up), versus **+8.2%** for the
point-in-time 200-name universe. The footer gives the example date and count:
**459 directed edges** in the full graph, with **12 shown among the 12
displayed nodes**.

Unlike `fig0`, which is a four-card explainer, this is a graph view with one
worked connection and a print-ready layout. The snapshot is illustrative and
exploratory, not a validated alpha.

## 8. `fig8_equations.png` — the method in equations

A plain 11.0 × 8.8 in equation sheet with five labelled blocks and short
plain-language labels, no cards or workbench strip:

1. **Absorption ratio.** `AR = λmax(C) / Σᵢ₌₁ᴺ λᵢ(C)`. `C` = 15-asset
   return correlations over 126 sessions, `λmax` = largest eigenvalue,
   `N = 15` (the denominator sums all 15 eigenvalues); independent assets
   give `AR = 1/15 = 6.7%`, and higher AR means one factor dominates.
2. **VIX (fear gauge).** `VIX = 100 × √(30-day implied variance)`. VIX is
   CBOE's published 30-day expected S&P 500 volatility; stress when `VIX ≥ 30`.
3. **Momentum (126−21).** `Mom = Pₜ₋₂₁ / Pₜ₋₁₂₆ − 1`, risk-adjusted as
   `z = Mom / σ⁽⁶³⁾`. Price 21 sessions ago versus 126 sessions ago, divided
   by 63-day volatility; buy the top 10 with at most two names per sector.
4. **Downside lead-lag edge.** On leader-down days,
   `Linkᵢ→ⱼ(lag) = corr(leader return at t−lag, follower return at t)`, then
   keep a link only if `Link*ᵢ→ⱼ > Link*ⱼ→ᵢ + 0.05` and `t* > 2.5`; top-3
   incoming links per follower.
5. **Peer score.** `Peer score_j = Σ_leaders (weight × leader return) /`
   `Σ_leaders weight`; weight = the kept link from step 2, leader return =
   its last 21-session return.

Regenerate only this figure with:

```bash
venv/bin/python backend/poster_figures.py --only equations
```

## Definitions and sources

- **Absorption ratio:** `AR = λ₁ / Σλᵢ`, where `λᵢ` are the eigenvalues of the
  15-asset correlation matrix of daily log returns over the last 126 sessions
  (returns through the prior close). Source: Kritzman, Li, Page & Rigobon
  (2011), *Principal Components as a Measure of Systemic Risk*, *Journal of
  Portfolio Management*.
- **Stress percentile:** the rank of `AR` in its trailing 504-session
  distribution (about two years). It is a percentile, not a fixed ratio.
- **VIX:** the Cboe Volatility Index, the 30-day expected S&P 500 volatility
  implied by SPX option prices. Published by Cboe; it is not recalculated here.
  Source: Cboe Global Markets, *Cboe Volatility Index (VIX) Methodology*.
- **20-day / 200-day average:** simple mean of the last 20 / 200 SPY closes.
  These are standard moving averages, not novel indicators.
- **252 sessions:** about 12 months of trading days.
- **GSB-2:** the project's "graph stress buy" rule, version 2. It combines the
  cross-asset stress measures above with the 20-day trigger. Frozen protocol:
  [`backend/GRAPH_BUY_PROTOCOL_V2.md`](../../backend/GRAPH_BUY_PROTOCOL_V2.md).

## Caveats

- Retrospective 2007–2026 sample; the historical holdout has already been
  inspected. The clean test is the append-only forward ledger, which currently
  has no recorded signals in either the primary or the secondary ledger.
- Overlapping 12-month windows overstate the sample size; the non-overlapping
  check has only 8 long-horizon events.
- This is a cash-deployment overlay, not a stand-alone in/out strategy. Costs,
  taxes, market impact and borrow are excluded.
- Research diagnostic, not investment advice.

Sources: `data/demo/market_graph_buy_v2.json`,
`data/demo/market_graph_buy_v2.md`,
`data/demo/buy_screener.json`,
`data/demo/buy_screener_forward_v2.json`,
`data/demo/buy_screener_secondary_forward_v2.json`,
`data/external/market_graph_v1/prices.csv`.
