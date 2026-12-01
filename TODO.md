DONE  Point-in-time universe (Wikipedia snapshots quarterly) + yfinance cache + identity validation
      827 tickers 2013-2026 -> 592 priceable, 44 recycled rejected, 191 delisted (unpriceable = upward bias, disclose)
DONE  Leak-free feature panel at 592 names (all features at date t use only data <= t, truncation test passes)
DONE  Walk-forward harness: point-in-time universe, rebalance, costs, benchmarks, metrics
      verified with an oracle signal (sharpe +39.8) and an inverted oracle (negative)
      baselines (pre-delisting adjustment): equal-weight sharpe 0.77 | random long-short -1.29
      adjusted for total-loss-on-death: EW 0.75 | random -1.47 (the bar to beat)
DONE  Total-loss-on-death rule for unpriceable index members
      235 unpriceable members (191 delisted + 44 recycled/rejected); 223 exits charged -100%
      12 still-current names held at 0%; no death
      equal-weight drag -34.8% cumulative / -2.52% annualized
      recommend + build_demo apply benchmark-equivalent drag to strategies
      strategy still cannot hold unpriceable names -> excess remains an upper bound
      run `make delisting`; writes data/demo/delisting.json + .md
DONE  LambdaRank on classic factors -> the floor: pre-drag Sharpe 0.07
      after delisting drag: LambdaRank -0.07, random -1.47, equal-weight 0.75
      (pre-drag comparison: 0.07 vs random -1.29 vs equal-weight 0.77)
- PageRank lead-lag feature -> ablation: first 100-name screen done (see below)
  full point-in-time panel / PIT top-100 at each rebalance still TODO
- GNN sector embeddings -> ablation (experiment #2)
DONE  FastAPI dashboard: /api/leaderboard + /api/history + /api/ablation + /api/backtest + served UI
      100-name liquid snapshot (top 100 current S&P 500 by 126d dollar volume)
      validation banner, SVG network (top 30, role/sector color, 1.5/2.5 toggle),
      searchable/filterable/sortable 100-row table + CSV, rank movers,
      graph+classic research candidates, ablation panel, monthly rank history,
      click/keyboard focus with contributors + model score, architecture panel
      run `make demo-assets` once, then `make demo`; open http://127.0.0.1:8000
DONE  Long-only recommendation evaluator (top-N monthly vs PIT equal-weight)
      result: top 20 Sharpe 0.42 vs 0.71; top 30 excess +0.57% but Sharpe 0.48
      mean IC ~0.00; current ranker does not clear the buy-list bar
      run `make recommend`; writes data/demo/recommendations.json + .md
DONE  First graph-feature ablation (100-name demo, 2023-03-21 -> 2026-10-23)
      baseline 1.02 Sharpe / -3.25% excess; classic+graph 1.17 / +1.39%
      graph-only 1.50 / -2.47%; equal-weight 1.91
      graph improves the baseline but still trails equal-weight on Sharpe/vol/DD/hit
      latest walk-forward scores + top-20 candidates saved in data/demo/ablation.json
      next: PIT 592-name or PIT top-100 at each rebalance
DONE  Causal-resilience beta: beta-weighted market-shock seed -> reverse lead-lag PPR
      100-name demo 2026-10-23: 196 edges, beta/exposure corr +0.30
      most resilient COP/MCK/TMUS/MA; most fragile WDC/ABT/ORCL/NXPI
      panel + /api/resilience + make resilience; graph proxy, not causal ID
      next: validate on PIT panel / real shock events before trusting it
DONE  Future-link beta: walk-forward retention + formation models -> next graph -> dPageRank
      55 monthly snapshots / 54 transitions, 2026-10-23, 100 names
      retention AUC 0.680 vs persistence 0.698 (model loses; persistence is the bar)
      formation AUC 0.589 vs Adamic-Adar 0.513; precision@E 7.6% vs 1.8%
      forecast graph 196 -> 200 edges (91 kept, 109 new, 105 dropped)
      rising NOW/ADBE/KO; falling SCHW/LLY/SNPS
      panel + /api/future-link + make future-link; topology forecast, not a buy list
      next: scale to PIT panel, add link-weight prediction, test a formation-aware ranker
DONE  Diffusion beta: 20 shock scenarios -> directed cascade -> return distribution -> confidence
      100-name demo 2026-10-23: 196 edges, 20 shock days, 3-hop cascade, direct/diffused SNR corr +0.66
      highest confidence MPC/VLO/TMO/AMGN; lowest SNPS/META/COP/APH
      panel + /api/diffusion + make diffusion; scenario proxy, not a calibrated forecast
      next: test the three-head ensemble on the PIT panel
DONE  Joint 3-head ablation: 41 monthly out-of-sample folds, next-21d returns
      future link best single return head: IC +0.014 (t 0.93), LS Sharpe 0.71
      resilience is a risk head: vol IC -0.137, drawdown IC -0.095 (t -4.94)
      diffusion is a downside head: downside spread +5.12%
      method-map 0.5x resilience weight hurts return: drop resilience Sharpe 0.94 vs 0.18
      chart .local/heads_ablation.png; report data/demo/head_ablation.*
DONE  PIT test rewritten around real long-only returns, not only LS spread
      146 monthly folds 2014-08-01 -> 2026-09-11, top-20 equal-weight, 10/25 bps costs
      reports CAGR/vol/Sharpe/maxDD/excess + one-sided t/p + bootstrap CI
      equal-weight +14.77% CAGR / 0.92 Sharpe (the bar)
      future link +19.59% gross / +17.39% net CAGR, 0.97 Sharpe, +0.21%/mo net excess (p 0.068)
      future link expected-PR variant +18.45% net CAGR, 1.03 Sharpe, +0.29%/mo (p 0.022)
      but not better than momentum head-to-head (p 0.307) and -0.13%/mo on 200 names (p 0.805)
      buffer-10 run consistent (+0.23%/mo, p 0.071): edge is cohort-sensitive, not durable
      resilience is a risk ranking (vol IC +0.089, p<0.001), not a return signal
      diffusion return contribution indistinguishable from zero
      report data/demo/head_pit_eval.* + .local/heads_pit_equity.png
      `make heads-eval-pit`, `make heads-eval-pit-wide`, `--rebalance-buffer 10`
DONE  Pre-registered sandbox gate: date split, style-neutral alpha, deflated Sharpe, trial ledger
      89/24/33 development/validation/holdout folds; 42 logged trials
      future link Δ: +0.38%/mo vs momentum in development, -0.02% validation, -0.61% holdout (DSR 0.075)
      future link expected: +0.54% / -0.23% / -0.55% (DSR 0.102); both fail the gate
      edge is concentrated in 2014-2021 and does not survive 2022-2026
      momentum-residual variants implemented but need a rebuilt panel to score
      `make sandbox-run`, `make sandbox-eval`; report data/demo/sandbox_eval.*
DONE  Method search after rebuilding the PIT panel: 27 signal/selection variants
      selected 80/20 expected-PR × momentum blend on dev+validation: +0.29% / +0.17%/mo
      holdout reversed to -0.73%/mo vs momentum (p 0.796); alpha -0.27%/mo (t -0.69)
      H2 momentum residuals also fail: -0.57%/mo (expected) and -1.54%/mo (Δ)
      no candidate out of 27 had positive holdout incremental excess vs momentum
      exploratory only: H2 expected residual top-10 holdout Sharpe 1.99 / DD -8.6%,
      but dev Sharpe 1.02 and validation 0.24, so it is not consistent
      conclusion: no return alpha left to tune; further search on these folds = overfitting
      `make method-search`; report data/demo/method_search.*
DONE  H3 firm-state link features: follower/leader momentum, recent return, vol, downside
      pair features 14 -> 22; expected-residual return IC +0.020 (t 2.15), expected vol IC +0.060
      holdout still -0.76%/mo vs momentum (p 0.801), DSR 0.040; conditional momentum filters also fail
      conclusion unchanged: topology/risk value, not return alpha
DONE  LightGBM link model on future-link-exp: 15-leaf/80-round pairwise classifier
      holdout vs momentum: expected -0.93%/mo, delta -1.03%/mo; selected search candidate -1.00%/mo
      topology wash: retention AUC 0.688 vs 0.677; formation AUC 0.577 vs 0.588
      logistic + LGBM artifacts saved separately; no return edge
DONE  Future-link v2 on future-link-exp: continuous edge weights + direct return bridge
      128 folds; edge-weight ridge/LGBM PageRank holdout -0.83 to -0.93%/mo vs momentum
      direct return ridge +0.45%/mo holdout (p 0.047) but val -0.66, alpha t -0.79, DSR 0.152
      rolling/rank direct variants remove the holdout edge; no v2 candidate clears the gate
      design + option ledger backend/FUTURE_LINK_V2.md; report data/demo/future_link_v2.*
DONE  v2 long-short/neutral diagnostics from cached per-fold scores
      direct ridge dollar long-short holdout +2.03%/mo net, but beta-neutral -0.18% (it is beta)
      sector-demeaned holdout +1.92%/mo net (gross t 1.81, p 0.040); dev/val ~0
      no consistent cross-sectional alpha; report data/demo/v2_long_short.md
DONE  v2 breadth check at 200 names (fits RAM; 629 would OOM at ~10.6GB)
      edge-weight and direct-ridge holdout all negative; direct LGBM +0.25%/mo (p 0.402, DSR 0.594)
      breadth hurts, so the full 629-name refactor is not worth it for return alpha
      report data/demo/future_link_v2_200.*
DONE  Cross-asset graph stress buy signal: 15-node graph (SPY, 9 sectors, credit, rates, gold, dollar)
      absorption ratio top decile or VIX>=30 + SPY>20d MA; 36 signals 2007-2026
      252d mean +23.0%, hit 100%, excess +10.6% (CI +5.3,+15.8); non-overlap 8 signals, t 5.87
      63d weaker (+5.8%, excess +2.9%, CI includes 0); realized-vol benchmark negative
      append-only forward ledger; `make graph-buy`; report data/demo/market_graph_buy.*
DONE  Timed buy screener: GSB-2 timing + risk-tiered stock baskets
      balanced (PageRank, beta ~1.0) / barbell (50% PageRank + 50% high-beta, beta ~1.37)
      / risk-on (top-20 beta, beta ~1.73); 35 signals, 6 episodes, 2014-08-01 -> 2026-09
      barbell +2.20%/21d, +2.66%/63d, +18.17%/252d vs SPY; 9/9 split x horizon cells positive
      risk-on +2.81%/21d, +34.29%/252d but a beta bet; worst 252d DD -47% (barbell -41%)
      balanced 21d matches the v1 timed-stock report exactly (+1.59%, splits +1.78/+2.38/-0.39)
      current state no_signal (last 2025-09-03, 297 sessions); watchlists only; ledger open
      dashboard panel + /api/buy-screener; `make buy-screener`; data/demo/buy_screener.*
      protocol backend/BUY_SCREENER_PROTOCOL.md; do not promote from the inspected history
DONE  Event-conditional rebound selection for the specific-stock leg
      searched 25 event-conditional scores on dev+val at GSB-2 dates
      reversal + drawdown family dominates; 84d lookback best of 21/42/63/84/126
      conditional on timing: IC ~+0.02 all month-ends vs +0.15 at signals (t 4.06)
      final: top-10, above 20d MA confirmation, 21 sessions
      +2.72% vs EW / +3.55% vs SPY per 21d; 63% names > EW, 66% names > SPY
      holdout names 56% > EW / 54% > SPY; splits vs SPY +3.81 / +4.42 / +1.18
      beta 1.11; worst 21d DD -22%; 6-7 PIT sectors; leave-one-episode-out stable
      current rebound list beta 1.06 (BKNG, FSLR, APP, TMUS, F, TTWO, NXPI, ...)
      63d/252d holdout weaker -> tactical 21-session default, not deployment list
DONE  Novel stock-leg attempts (all failed to beat the simple rebound)
      longer PageRank: 252d IC +0.035 vs 126d +0.033; 63/21 weaker; blend +0.029
      leader-rebound graph propagation: IC ~+0.01; blends worse than rebound
      multi-window PageRank blends: no improvement
      sector ETF momentum negative (-0.11 weighted, -0.06 best sector)
      sector-neutral and residual reversal: lower IC/return than absolute reversal
DONE  Secondary timing for more entries (VIX 25 vs 30)
      same h84 rebound top10; 53 entries / 7 episodes vs 35 / 6
      +2.76% per 21d vs SPY (episode t 4.69); holdout +1.84%
      with 21-day dedup: 32 independent entries, +2.07%, episode t 5.73
      splits +2.8 / +3.4 / +1.3; own ledger buy_screener_secondary_forward_v2.json
      fast 10d MA: 61 entries but episode t 1.68 (overlapping tranches)
      pullback signals: no edge; sector-level triggers: IC +0.047, -0.18% excess
DONE  Novel gap-filler screen: 25 stock ideas + 8 timing ideas, pre-registered
      stock top-10 weekly 21d, off-GSB and event regimes, 20bps, 613 grid dates
      no stock idea positive in dev+val+hold; best all-date trend_efficiency +0.15%/mo (t 0.37)
      off-regime best trend_efficiency +0.12%, coskew_low +0.09%; both t < 0.3
      timing positives: rates_easing +0.50%, absorption_release +0.43%, dollar_risk_on +0.22%
      GSB pairing positive in all splits: combo_hold_coskew_low +0.34%/mo
      vs always-rebound +0.77% (CI +0.05,+1.38) but t 0.94; random/EW controls +0.41/+0.42
      conclusion: one weak exploratory pairing, no validated gap filler
      `make novel-gap`; report data/demo/novel_gap_methods.*; cache .local/novel_gap_records_v1.pkl
DONE  Direct head-to-head: coskew vs the existing GSB-hold rebound method
      existing GSB-hold: +0.14%/mo net excess EW, t 0.69, 16% coverage
      coskew gap filler: +0.34%/mo, t 0.94; paired +0.19% (CI -0.23,+0.55), not significant
      absolute deployment: 3.3%/0.36 Sharpe -> 14.0%/0.78, but random/EW gap controls ~10.4%/0.66
      coskew at GSB events is worse than rebound: -0.33% (CI -0.62,-0.06)
      shorter: coskew is a gap-filler lead only; do not replace the event basket
      `make coskew-compare`; report data/demo/coskew_vs_existing.*
DONE  Forward ledger for the combined GSB-2 rebound + coskew gap filler
      weekly snapshot (or state change), entry next close, 21-session settlement
      first snapshot 2026-11-06 gap_coskew: ADI NTAP TXN MCHP WMB CSCO HPE DELL AMD PWR
      pending entry until panel advances; append-only, settlement fills in place
      `make coskew-forward`; data/demo/coskew_gap_forward.{json,md}
DONE  Lead-lag re-definition after finding a PageRank tie/liquidity artifact
      Stage A reverse_pagerank was mega-cap tie-breaking, not a lagger signal; superseded
      corrected 5 directions x 18 leader/lagger scores, jittered ties, isolated nodes removed
      only downside__peer_momentum_21 positive in dev+val+hold: +0.17 / +0.69 / +0.83
      base IC +0.0141 (t 3.24), DV percentile 0.50, beta 1.01, 50bps +0.107
      vs random +0.69 (CI +0.18,+1.14); shuffled placebo -0.16; own momentum -0.20
      base + top_k=5 robust across splits; long/short windows weaker; lag2 fails 50bps
      vs existing GSB method: +0.14 -> +0.45%/mo, paired +0.31 (CI +0.002,+0.63), weak sign
      peer at GSB events worse than rebound -> gap-filler only
      `make lead-lag-redefine`, `make lead-lag-peer-robust`, `make peer-compare`
      reports data/demo/lead_lag_redefine.*, lead_lag_peer_robust.*, peer_vs_existing.*
DONE  Tertiary sleeve tests on top of GSB-2 + peer
      conditional peer edge strongest below 200d / high VIX / drawdown; ~0 in calm uptrends
      tested dispersion gate, secondary VIX25 rebound, calm momentum/lowvol/quality
      base peer $57.7k; raw calm+low-dispersion->momentum $70.9k but 2026 picks 8/10 semis
      final risk-adjusted + sector-capped + 252d: $71.2k, vol 21.1%, Sharpe 0.87, avg maxDD -29.4%
      without 2026 $69.9k; without 2025-26 $68.4k; beats same-panel peer on return/Sharpe/DD
      SPY/cash/lowvol/quality/secondary rebound all lower the final $10k
      `make peer-conditional`, `make peer-tertiary`; reports data/demo/peer_conditional.*, peer_tertiary.*
DONE  Forward ledger for GSB-2 rebound + downside peer-momentum gap filler
      refreshed panel to 2026-11-24; force-refreshed 9 legacy mega-cap caches
      cross-asset GSB refreshed to 2026-11-25; state no_signal, gap sleeve active
      seed snapshot 2026-11-24 gap_peer: DIS SCHW SYK TGT APP ADP MCD ORCL LIN AAPL
      entry next session close; settle 21 sessions later; seed explicitly flagged
      coskew control seed: CRWD PSX MPC WMB AVGO XOM SLB AMD CVX DVN
      `make peer-forward` / `--seed-latest`; data/demo/lead_lag_peer_forward.{json,md}
DONE  Fix forward-ledger date handling after the 11/06 vs 11/25 question
      ledger records snapshots on/after created_at; earlier dates are watchlist
      `--seed-latest` explicit opt-in for a flagged seed at the latest close
DONE  Refreshed poster figures to 2026-11-25 cross data (62 signals unchanged)
      `make poster-figures`; fig0-3/fig5 rebuilt; fig4 presentation figure added
DONE  October walk-forward replay for peer gap (2026-10-09 start)
      7 weekly dates, 3 settled 21d baskets, 4 pending at 2026-11-24
      candidate +1.58 / +1.45 / -4.08 net; mean -0.35% vs cash, 2/3 positive
      coskew control -10.71%; random -1.05%; shuffled -2.90%; own momentum -9.21%
      small and negative-ish: sanity check only, not validation
      `make peer-replay`; data/demo/peer_replay_2026-10-09.*

TODO  Chatbot tool -> leaderboard UI (optional; standalone dashboard already works)
