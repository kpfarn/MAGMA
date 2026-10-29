DONE  Point-in-time universe (Wikipedia snapshots quarterly) + yfinance cache + identity validation
      827 tickers 2013-2026 -> 592 priceable, 44 recycled rejected, 191 delisted (unpriceable = upward bias, disclose)
DONE  Leak-free feature panel at 592 names (all features at date t use only data <= t, truncation test passes)
DONE  Walk-forward harness: point-in-time universe, rebalance, costs, benchmarks, metrics
      verified with an oracle signal (sharpe +39.8) and an inverted oracle (negative)
      baselines: equal-weight index sharpe 0.77 | random long-short sharpe -1.29 (the bar to beat)
TODO  Total-loss-on-death rule for the 191 unpriceable delistings (or a quantified bias bound)
DONE  LambdaRank on classic factors -> the floor: Sharpe 0.07
      beats random long-short (-1.29), loses to equal-weight (0.77)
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
TODO  Chatbot tool -> leaderboard UI (optional; standalone dashboard already works)
