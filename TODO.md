DONE  Point-in-time universe (Wikipedia snapshots quarterly) + yfinance cache + identity validation
      827 tickers 2013-2026 -> 592 priceable, 44 recycled rejected, 191 delisted (unpriceable = upward bias, disclose)
DONE  Leak-free feature panel at 592 names (all features at date t use only data <= t, truncation test passes)
DONE  Walk-forward harness: point-in-time universe, rebalance, costs, benchmarks, metrics
      verified with an oracle signal (sharpe +39.8) and an inverted oracle (negative)
      baselines: equal-weight index sharpe 0.77 | random long-short sharpe -1.29 (the bar to beat)
TODO  Total-loss-on-death rule for the 191 unpriceable delistings (or a quantified bias bound)
TODO  LambdaRank on classic factors -> the floor. Must beat random long-short (-1.29), not zero
- PageRank lead-lag feature -> ablation: does OOS IC/Sharpe improve? (experiment #1)
- GNN sector embeddings -> ablation (experiment #2)
TODO  Ship: FastAPI endpoint -> chatbot tool -> leaderboard UI
