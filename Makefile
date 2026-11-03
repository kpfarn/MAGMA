PY ?= venv/bin/python

.PHONY: demo backtest backtest-fast serve pagerank pit-universe prices panel features universe100 recommend ablation resilience future-link diffusion heads-eval heads-eval-expanded delisting demo-assets

# One command: build the cached reports if needed, then serve the dashboard.
demo:
	@test -f data/demo/backtest.json || $(MAKE) backtest
	@test -f data/demo/delisting.json || $(MAKE) delisting
	@test -f data/demo/resilience.json || $(MAKE) resilience
	@test -f data/demo/future_link.json || $(MAKE) future-link
	@test -f data/demo/diffusion.json || $(MAKE) diffusion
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

# Cached point-in-time source data -> adjusted prices -> canonical market panel.
pit-universe:
	cd backend && ../$(PY) universe.py

prices:
	cd backend && ../$(PY) prices.py

panel:
	cd backend && ../$(PY) panel.py

features:
	cd backend && ../$(PY) features.py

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

# Future-link beta: retention + formation models and Δ PageRank.
future-link:
	cd backend && ../$(PY) future_link.py

# Diffusion beta: 20 shock scenarios → directed cascade → confidence score.
diffusion:
	cd backend && ../$(PY) diffusion.py

# Total-loss-on-death adjustment for unpriceable index members.
delisting:
	cd backend && ../$(PY) delisting.py

# Joint head ablation: return/risk prediction + chart in .local/.
heads-eval:
	cd backend && ../$(PY) head_ablation.py

# Expanded three-head test: wider liquid cohort, long history, all head subsets,
# and a coarse blend-weight sensitivity grid. Writes a separate report/artifacts.
heads-eval-expanded:
	cd backend && ../$(PY) head_ablation_expanded.py

# Precompute leaderboard snapshots + monthly rank history for the dashboard.
demo-assets:
	cd backend && ../$(PY) build_demo_assets.py
