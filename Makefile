PY ?= venv/bin/python

.PHONY: demo backtest backtest-fast serve pagerank universe100 recommend ablation resilience demo-assets

# One command: build the cached backtest/resilience if needed, then serve the dashboard.
demo:
	@test -f data/demo/backtest.json || $(MAKE) backtest
	@test -f data/demo/resilience.json || $(MAKE) resilience
	cd backend && ../$(PY) -m uvicorn app:app --reload

# Full precompute including LambdaRank (~4 min).
backtest:
	cd backend && ../$(PY) build_demo.py

# Baselines only (~1 min).
backtest-fast:
	cd backend && ../$(PY) build_demo.py --skip-ranker

serve:
	cd backend && ../$(PY) -m uvicorn app:app --reload

pagerank:
	cd backend && ../$(PY) pagerank.py

# Rebuild the packaged 100-name demo universe from data/raw + data/panel.
universe100:
	cd backend && ../$(PY) build_demo_universe.py

# Long-only top-N report vs the point-in-time equal-weight index.
recommend:
	cd backend && ../$(PY) recommend.py

# Graph-feature ablation: baseline vs classic+graph vs graph-only.
ablation:
	cd backend && ../$(PY) ablation.py

# Causal-resilience beta: market-shock exposure on the lead-lag graph.
resilience:
	cd backend && ../$(PY) resilience.py

# Precompute leaderboard snapshots + monthly rank history for the dashboard.
demo-assets:
	cd backend && ../$(PY) build_demo_assets.py
