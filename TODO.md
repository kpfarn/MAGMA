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
TODO  Chatbot tool -> leaderboard UI (optional; standalone dashboard already works)
