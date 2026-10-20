DONE  Point-in-time universe (Wikipedia snapshots quarterly) + yfinance cache + identity validation
      827 tickers 2013-2026 -> 592 priceable, 44 recycled rejected, 191 delisted (unpriceable = upward bias, disclose)
DONE  Leak-free feature panel at 592 names (all features at date t use only data <= t, truncation test passes)
TODO  Total-loss-on-death rule for the 191 unpriceable delistings (or a quantified bias bound)
TODO  Walk-forward harness: purged splits with embargo, realistic costs, benchmarks (equal-weight, cap-weight, momentum)
TODO  LambdaRank on classic factors -> the floor. Non-negotiable. Everything else is measured against it
- PageRank lead-lag feature -> ablation: does OOS IC/Sharpe improve? (experiment #1)
- GNN sector embeddings -> ablation (experiment #2)
TODO  Ship: FastAPI endpoint -> chatbot tool -> leaderboard UI
