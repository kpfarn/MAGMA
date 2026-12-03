# PageRank Lead-Lag Research Workbench + Magma Portfolio

**One line:** A full-stack workbench that turns daily prices into a directed lead-lag stock network, ranks with PageRank, and honestly reports it does not beat a simple benchmark — plus a polished "Magma" portfolio UI on top.
**Repo:** capstone (dev) — FastAPI research dashboard + Magma portfolio workspace + Next.js research chat. CI runs JS lint and Playwright E2E; Python tests run locally.

## 1. Problem
PageRank on an undirected correlation matrix ≈ the market factor (ranks the most market-like stock, not a leader). Fix: make the graph **directed and lag-aware** via cross-correlation at nonzero lags. Every screen is labeled screen/beta, not a buy list.

## 2. Research dashboard
- Single self-contained HTML, no CDN/build step; one-command demo (`make demo` → :8000).
- 100-name PageRank leaderboard: search, role/sector filters, sort, 1-mo rank change, row click/keyboard focus, CSV export.
- Interactive SVG network (top 30), plain SVG/JS; hover/click pins a one-hop explanation.
- Rank movers, graph+classic candidates, ablation, 3 beta panels, walk-forward backtest, architecture panel.
- Validation warning banner shown first: the 592-name book fails the buy-list gate.

## 3. Magma portfolio site (product layer)
Branded "Magma" (dark theme, red accent, Jost), served at `/portfolio`; Figma-inspired, account-free (holdings in browser localStorage only).
- Home: value KPI + today's return, 8-ticker watchlist, emblem panel, action tiles (Buy/Sell/Market Analysis).
- Portfolio view: holdings table (name, shares, buy date, P/E, 30d vol, value, sector), select-all, sort, view modes.
- Portfolio chart with range selector (Today / 1w / 3m / YTD / 5y). Today uses one-minute intraday bars when available, and 1w uses 15-minute bars; the chart plots the selected holdings' current share counts at market value, subtracts mid-range cash additions so purchases do not create jumps, and shows percent change from the range start on hover.
- Stock detail: the same range selector and chart formatting as the portfolio view, plus a price chart, stats (price, P/E, 1d/21d change, 30d vol, 52-wk range, annual revenue/net income), and a grounded research snapshot.
- Holdings editor: shares/$ amount, cost, buy date, autocomplete, remove confirm. "Recommend a stock buy" reads the current focus list and current legs; it does not place trades.

## 4. Technical highlights (careful work)
**Data & PIT correctness**
- Quarterly S&P 500 membership expanded to daily rows, incl. unpriceable names; v2 contract separates observed returns from total-loss/imputed sensitivity series (flagged).
- asset_master, ticker_aliases, exit_events, manifest; aliases only same-issuer (FB→META); auto_adjust=True with sidecar proof; legacy caches unverified; partial-history gaps visible.

**Delisting / survivorship**
- 821 canonical IDs, 592 priceable; 219 unpriceable exits charged −100% at next snapshot; 10 current + 5 partial flagged; drag −5.59%/yr (−77% cum). Assumption, not recovered prices.

**Graph construction**
- Vectorized lag correlations: one matrix product per lag → ~0.3s for 100 names.
- Row-top-k sparsification (best 3 outgoing), directedness rule with margin, signed aggregation.
- Two thresholds (min_t 1.5 dense / 2.5 strict) toggle graph, table, movers, candidates, history.

**Research heads (all beta)**
- Causal resilience: beta-weighted market-shock node → personalized PageRank over reverse graph; mass = shock exposure.
- Future link v1: walk-forward retention + formation L2 logistic models; Δ PageRank. Formation beats Adamic-Adar (AUC 0.588 vs 0.514, precision@E 7.4% vs 1.9%); retention loses to current-edge strength.
- Future link v2 (future-link-exp): continuous edge weights + direct return bridge (Ridge/LightGBM). Direct ridge holdout +0.45%/mo (p 0.047) is regime-specific; long-short +2.03%/mo is a beta bet (beta-neutral −0.18%); 200-name breadth doesn't help. No candidate clears the gate.
- Diffusion: 20 shock days propagated over reverse graph (max_lag hops, decay 0.5, blend 0.65) → per-stock 20-scenario distribution → [0,1] confidence.

**Statistical discipline**
- Joint 3-head ablation: 41 monthly folds, Spearman IC, t-stat, top-minus-bottom, LS Sharpe, vol/drawdown IC; leave-one-out + blends.
- PIT head test: 146 folds (2014-08→2026-09), long-only CAGR/Sharpe/DD, 10 bps costed net, bootstrap intervals, one-sided t, Holm correction, paired tests.
- Pre-registered sandbox: frozen date split + promotion gate (holdout ≥+0.30%/mo, p<0.05, deflated-Sharpe ≥0.95, positive style-neutral alpha, sign consistency, non-negative 200-name cohort). Both candidates fail; 42 trials logged.
- Method search: 27 variants, dev+val, holdout read once → best reversed to −0.73%/mo vs momentum; zero positive.
- Prospective ledger refuses if panel >7 days stale; idempotent; 21-session gap; rejects changed protocol settings.
- H3 firm-state features: 14→22 columns, rank IC +0.020 (t+2.15), vol IC +0.060 — holdout still trails momentum.

## 5. Honest results (the thesis)
| Screen | Result |
|---|---|
| 592-name top-20 long-only | 5.20%/yr, 0.20 Sharpe vs 7.20%/0.47 EW → fails gate |
| Graph ablation (100) | classic 1.26 vs classic+graph 0.95 vs EW 1.89 Sharpe → graph doesn't help |
| Future-link formation (v1) | AUC 0.588 vs Adamic-Adar 0.514 → topology, not alpha |
| Future-link v2 direct ridge | +0.45%/mo holdout (p 0.047) → regime-specific, fails gate |
| Future-link v2 long-short | +2.03%/mo holdout → beta bet (beta-neutral −0.18%) |
| Future-link v2 breadth (200) | direct LightGBM +0.25%/mo (p 0.402) → not significant |
| Joint 3-head (41 folds) | future link best IC +0.012 (t+0.73, n.s.); method-map blend −0.03% |
| PIT head test (146 folds) | future-link net +17.39% CAGR/0.97 Sharpe; edge vanishes at 200 names |
| Sandbox holdout | both variants trail momentum −0.55 to −0.61%/mo → fail all gates |
| Method search (27 variants) | best holdout −0.73%/mo vs momentum; zero positive |
| Delisting drag | −5.59%/yr (−77% cum) on equal-weight |

Conclusion: future link is a weak, cohort-sensitive topology signal — not a durable edge or buy list. Value = rigorous negative result + reproducible pipeline.

## 6. Quality engineering
- Backend unittest suite (`venv/bin/python -m unittest discover -s backend -p 'test_*.py'`) plus Playwright E2E.
- CI: GitHub Actions lint on push; Playwright E2E on push/PR with cache + artifacts. Python tests are currently local-only.
- Husky + lint-staged; biome 2.5 + ultracite 7.8; Drizzle + Postgres; NextAuth 5 (email + guest); Vercel Blob; Redis rate limiting.
- OpenTelemetry + Vercel Analytics; AI SDK 7 multi-provider routing; RSC, Server Actions, resumable streams, artifact editors, diff view; Radix accessibility.

## 7. Talking points (non-technical)
- Honest reporting: dashboard opens with a warning; beta panels labeled proxies.
- No p-hacking: pre-registered sandbox, frozen split, promotion gate, experiment log, holdout read once.
- Survivorship bias: unpriceable exits charged as total losses; gaps flagged.
- Provenance: adjustment sidecars; legacy caches unverified; manifests per build.
- Reproducibility: one-command demo, Makefile targets, cached artifacts, pnpm pinned.
- Performance: vectorized graph ~0.3s; same-day cache; cold-start fallback.

## 8. Figures

The stock lead-lag graph is the research workbench; its return evaluation is
the honest negative result in §5. The strongest medium-term result is a
**different, cross-asset graph**: the stress buy signal, **GSB-2**.

**GSB-2 in one sentence.** It pays attention to two things: is the market
stressed (one common factor taking over, or VIX ≥ 30), and has SPY turned back
up through its 20-day average?

**What each piece means.**

- **Cross-asset stress.** Across 15 liquid ETFs/indices (10 equity sectors,
  2 credit, 3 rates/gold/dollar), compute the correlation matrix of daily log
  returns over the last 126 sessions. The **absorption ratio** is the first
  common factor's share of total variance:
  `AR = λ₁ / Σᵢ₌₁¹⁵ λᵢ`.
  If the 15 assets moved independently, `AR = 1/15 = 6.7%`; the latest window is
  about 39%. Stress means `AR` is in the top 10% of its own trailing two years
  (a percentile, not a fixed level). Method: Kritzman, Li, Page & Rigobon
  (2011), *Principal Components as a Measure of Systemic Risk*, *Journal of
  Portfolio Management*.
- **VIX.** CBOE's VIX is the options market's 30-day expected S&P 500
  volatility. It is published by CBOE, not calculated here. `VIX ≥ 30` is a
  common high-fear convention, not a CBOE rule. Stress is on if either measure
  fires.
- **GSB-2** is this project's name for the combined rule ("graph stress buy",
  version 2), not a published index. The frozen protocol is
  [`backend/GRAPH_BUY_PROTOCOL_V2.md`](backend/GRAPH_BUY_PROTOCOL_V2.md).

**The trigger.** If stress is on **and** SPY closes back above its 20-day
average (the mean of the last 20 closes), buy at the next close and hold 252
sessions (about 12 months). If no GSB-2 window is open, the trend rule holds
SPY while it is above its 200-day average (the mean of the last 200 closes, read
at the prior close); otherwise it holds cash. Both moving averages are
standard.

Sources: Kritzman, Li, Page & Rigobon (2011); Cboe Global Markets, *Cboe
Volatility Index (VIX) Methodology*; frozen GSB-2 protocol in
[`backend/GRAPH_BUY_PROTOCOL_V2.md`](backend/GRAPH_BUY_PROTOCOL_V2.md).

Fig 7 shows the downside lead-lag architecture in a compressed landscape
layout: a circular leader → follower network, a worked MSFT → PYPL example,
and a settled 21-session score-vs-actual sample (top-10 +11.3% vs universe
average +8.2%), with the two support cards stacked on the right;
Fig 8 is the equation sheet: absorption ratio, VIX (fear gauge), 126-21
risk-adjusted momentum, the downside-conditioned lead-lag edge test, and
the leader-weighted peer score;
Fig 1 gives the data behind each GSB-2 timing step;
Fig 2, **How the Methods Perform on a Market Slice**, shows the two switch
methods against SPY; the dashboard method menu adds the original method baseline
and simple peer-only, momentum-only, and 0.5%-margin baselines. The moderate risk-adjusted, sector-capped momentum overlay is in Fig 4; the 2008 crisis is shown in Fig 1 as
SPY drawdown, not spliced into the 2014–26 stock-sleeve line; Fig 3 is the
48-setting timing robustness check; Fig 4 is the final-$10k / risk comparison
for the gap sleeve; Fig 5 is the method decision path: GSB-2 timing first, then
the rebound event sleeve or the gap-date sleeve-momentum switch; Fig 6 is the
no-leverage method menu (risk-controlled switch and return-max switch), with
separate average- and worst-offset drawdown panels. In the dashboard, the
growth chart and drawdown map sit side by side, and one method-visibility toggle
controls both.
Details in [`docs/figures/README.md`](docs/figures/README.md); regenerate the
timing figures with `make poster-figures` and the gap-filler figure with
`make presentation-figures`.

![lead-lag architecture](docs/figures/fig7_lead_lag_architecture.png)

![method equations](docs/figures/fig8_equations.png)

![method decision path](docs/figures/fig5_recommendation_pipeline.png)

![method](docs/figures/fig1_method.png)

![How the Methods Perform on a Market Slice](docs/figures/fig2_result.png)

![robustness](docs/figures/fig3_robustness.png)

## 9. Gap-filler extension (exploratory)

Between GSB-2 windows the baseline holds cash. The research extension replaces
that cash sleeve with a downside-conditioned lead-lag peer-momentum top-10.
The first lead-lag pass was misleading: PageRank ties resolved by name order,
so the “top” names were a mega-cap/liquidity portfolio. After jittering ties,
excluding isolated nodes and reporting the basket’s dollar-volume percentile,
the surviving sign is peer momentum: +0.17 / +0.69 / +0.83% in development /
validation / holdout, cross-sectional IC +0.014 (t 3.24), dollar-volume
percentile 0.50, beta 1.01. It beats random and shuffled-score placebos and
survives 50 bps, but the improvement over the existing cash method is
borderline (+0.31%/mo, 95% CI +0.00 to +0.63). Treat it as a weak sign, not a
validated alpha; the prospective ledger is the next step.

A tertiary overlay tests whether a different sleeve helps when peer’s edge is
weak. When SPY is above its 200-day average, VIX < 20, and peer-score
dispersion is below its trailing 1-year median, the method baseline uses
126-21 momentum divided by 63-day volatility, requires 252 sessions of price
history, and caps the top-10 at two names per sector; otherwise it keeps peer.
On $10,000 the method baseline is **$71.2k** versus **$57.7k** for same-panel peer, with
vol 21.1%, Sharpe 0.87 and avg maxDD −29.4% (worst −53.9%; peer: 21.1%, 0.79,
−30.2%, worst −53.9%).
Without 2026 the method baseline is $69.9k; without 2025–26 it is $68.4k. The raw plain
momentum version was $70.9k, but its 2026 picks were 8/10 memory/semiconductors
(SNDK, WDC, TER, STX, MU, GLW, INTC, LRCX): that gain was a sector bet. Capping
plain momentum at two names per sector dropped it to $58.1k. Risk-adjusting
first retains $71.2k without that concentration. SPY, cash, low-vol,
SEC-quality, and a secondary VIX-25 rebound overlay all lower the final value.
The momentum overlay remains exploratory; the next test is the prospective
ledger, not a claim that $71.2k is validated.

The current default candidate goes one step further: on gap dates, compare
the trailing two-period returns of the peer and risk-adjusted momentum sleeves and hold
the stronger one with a 0.5% margin; apply an 18% volatility target with no
leverage; GSB event dates always stay in rebound. On $10,000, **the risk-controlled switch**
is **$79.0k**, +689.7% total, +18.5%/yr, avg maxDD −21.0% (worst offset −26.5%).
The return-max switch is the research upper bound at $106.5k, +964.8% total,
+21.5%/yr, avg maxDD −26.3% (worst offset −53.9%).
The risk-controlled switch improves Sharpe, drawdown and delay robustness without borrowing.
Both are research prospects pending forward settlement. For risk tolerance, the
menu tiers are SPY same-grid (benchmark), risk-controlled switch (active), and
return-max switch (aggressive/research), alongside the original method and
simple peer-only, momentum-only, and 0.5%-margin baselines.

![gap sleeve tiers](docs/figures/fig4_peer_gap.png)

![method menu](docs/figures/fig6_method_menu.png)

