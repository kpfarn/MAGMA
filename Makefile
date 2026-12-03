PY ?= venv/bin/python

.PHONY: demo backtest backtest-fast serve pagerank pit-universe prices panel features universe100 recommend ablation resilience future-link future-link-v2 diffusion heads-eval heads-eval-expanded heads-eval-pit heads-eval-pit-wide heads-eval-pit-buffer heads-forward sandbox-run sandbox-eval method-search method-search-lgbm delisting demo-assets graph-buy buy-screener timed-stock timed-spread timed-spread-check novel-gap novel-gap-fast coskew-compare coskew-forward lead-lag-search lead-lag-redefine lead-lag-peer-robust peer-compare peer-forward peer-replay peer-method-example peer-conditional peer-tertiary peer-tertiary-rebuild lead-lag-explorer forward-update presentation-figures poster-figures novelty-data novelty-lab event-lab sleeve-lab switch-verify competitive-audit forward-tracker robustness-lab peer-100 production-v2 method-menu method-current v2-multiple-testing refresh

# One command: build the cached reports if needed, then serve the dashboard.
demo:
	@test -f data/demo/backtest.json || $(MAKE) backtest
	@test -f data/demo/delisting.json || $(MAKE) delisting
	@test -f data/demo/resilience.json || $(MAKE) resilience
	@test -f data/demo/future_link.json || $(MAKE) future-link
	@test -f data/demo/diffusion.json || $(MAKE) diffusion
	@test -f data/demo/market_graph_buy.json && test -f data/demo/market_graph_buy_v2.json || $(MAKE) graph-buy
	@test -f data/demo/buy_screener.json || $(MAKE) buy-screener
	@test -f data/demo/forward_tracker.json || $(MAKE) forward-tracker
	@test -f data/demo/robustness_lab.json || $(MAKE) robustness-lab
	@test -f data/demo/method_menu.json || $(MAKE) method-menu
	@test -f data/demo/method_current.json || $(MAKE) method-current
	@test -f data/demo/lead_lag_explorer.json || $(MAKE) lead-lag-explorer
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

# Nightly refresh: market data -> panel -> GSB-2/method reports the app reads.
# Use from a systemd timer or cron; the app reads the refreshed files in place.
# Stops at the first failing step so the previous good reports stay live.
refresh:
	$(MAKE) prices
	$(MAKE) panel
	$(MAKE) universe100
	$(MAKE) demo-assets
	$(MAKE) graph-buy
	$(MAKE) buy-screener
	$(MAKE) peer-compare
	$(MAKE) peer-tertiary-rebuild
	$(MAKE) peer-forward
	$(MAKE) forward-tracker
	$(MAKE) method-menu
	$(MAKE) method-current
	$(MAKE) resilience
	$(MAKE) diffusion
	$(MAKE) delisting

# Causal-resilience beta: market-shock exposure on the lead-lag graph.
resilience:
	cd backend && ../$(PY) resilience.py

# Future-link beta: retention + formation models and Δ PageRank.
future-link:
	cd backend && ../$(PY) future_link.py

# Experimental v2: edge-weight regression + direct return bridge.
future-link-v2:
	cd backend && ../$(PY) future_link_v2.py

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

# Dynamic point-in-time universe: long-only return paths, costs, and
# one-sided significance tests for every head and baseline.
heads-eval-pit:
	cd backend && ../$(PY) head_pit_eval.py

# Point-in-time 200-name breadth sensitivity, kept separate from the 100-name report.
heads-eval-pit-wide:
	cd backend && ../$(PY) head_pit_eval.py --universe-size 200

# 100-name turnover-buffer sensitivity; kept separate from the base report.
heads-eval-pit-buffer:
	cd backend && ../$(PY) head_pit_eval.py --rebalance-buffer 10

# Locked prospective holdout: append latest scores, settle matured signals.
heads-forward:
	cd backend && ../$(PY) head_pit_eval.py --forward-only

# Pre-registered historical sandbox: score momentum-residual variants.
sandbox-run:
	cd backend && ../$(PY) head_pit_eval.py --sandbox

# Apply the pre-registered split/alpha/deflated-Sharpe gate.
sandbox-eval:
	cd backend && ../$(PY) sandbox_eval.py

# Search signal/selection tweaks on dev+validation, read the holdout once.
method-search:
	cd backend && ../$(PY) head_pit_eval.py --sandbox --dump-scores ../data/demo/head_pit_details.json
	cd backend && ../$(PY) method_search.py

# Nonlinear LightGBM link model; writes separate lgbm report/details.
method-search-lgbm:
	cd backend && ../$(PY) head_pit_eval.py --sandbox --link-model lightgbm --dump-scores ../data/demo/head_pit_details_lgbm.json
	cd backend && ../$(PY) method_search.py --details ../data/demo/head_pit_details_lgbm.json --tag lgbm

# Cross-asset graph stress buy signal: event study, benchmarks, forward ledger.
graph-buy:
	cd backend && ../$(PY) market_graph.py --report

# Timed buy screener: GSB-2 timing + balanced/barbell/risk-on stock baskets.
buy-screener:
	cd backend && ../$(PY) buy_screener.py

# Pair the GSB-2 timing signal with a PageRank stock basket (v1 candidate).
timed-stock:
	cd backend && ../$(PY) timed_stock_signal.py

# Training-free 126-session PageRank long-short spread pipeline.
timed-spread:
	cd backend && ../$(PY) timed_stock_spread.py --report

# Fast ledger/current-state check for the 126-session spread.
timed-spread-check:
	cd backend && ../$(PY) timed_stock_spread.py --check

# Novel gap-filler screen: 25 stock ideas + 8 timing ideas, with GSB-2 pairings.
novel-gap:
	cd backend && ../$(PY) novel_gap_methods.py --rebuild

# Reuse the cached weekly records from the last novel-gap run.
novel-gap-fast:
	cd backend && ../$(PY) novel_gap_methods.py

# Direct head-to-head: coskew gap filler versus the existing GSB-2 rebound method.
coskew-compare:
	cd backend && ../$(PY) coskew_vs_existing.py

# Append-only prospective ledger for the GSB-2 rebound + coskew gap filler.
coskew-forward:
	cd backend && ../$(PY) coskew_forward.py --gap coskew
	cd backend && ../$(PY) competitive_audit.py
	cd backend && ../$(PY) forward_tracker.py

# First lead-lag definition screen (superseded for selection; see redefine).
lead-lag-search:
	cd backend && ../$(PY) lead_lag_search.py --rebuild

# Corrected leader/lagger definitions after the PageRank tie artifact.
lead-lag-redefine:
	cd backend && ../$(PY) lead_lag_redefine.py --rebuild

# Config robustness for the surviving downside peer-momentum signal.
lead-lag-peer-robust:
	cd backend && ../$(PY) lead_lag_peer_robust.py --rebuild

# Direct comparison: peer-momentum gap filler versus the existing GSB method.
peer-compare:
	cd backend && ../$(PY) peer_vs_existing.py

# Conditional analysis: when peer wins and whether a tertiary sleeve helps.
peer-conditional:
	cd backend && ../$(PY) peer_conditional.py

# Test tertiary sleeves: dispersion gate, secondary rebound, calm momentum.
peer-tertiary:
	cd backend && ../$(PY) peer_tertiary.py

# Recompute the peer/tertiary grid inputs from the current panel.
peer-tertiary-rebuild:
	cd backend && ../$(PY) peer_tertiary.py --rebuild

# Append-only prospective ledger for the GSB-2 rebound + peer-momentum gap filler.
peer-forward:
	cd backend && ../$(PY) coskew_forward.py --gap peer

# Walk-forward replay from 2026-10-09 (sanity check, not a clean forward test).
peer-replay:
	cd backend && ../$(PY) peer_replay.py --start 2026-10-09

# One command to refresh data and update both forward ledgers.
forward-update:
	cd backend && ../$(PY) prices.py
	cd backend && ../$(PY) panel.py
	cd backend && ../$(PY) market_graph.py --refresh --report
	cd backend && ../$(PY) coskew_forward.py --gap peer
	cd backend && ../$(PY) coskew_forward.py --gap coskew
	cd backend && ../$(PY) competitive_audit.py
	cd backend && ../$(PY) forward_tracker.py

# Precompute leaderboard snapshots + monthly rank history for the dashboard.
demo-assets:
	cd backend && ../$(PY) build_demo_assets.py

# One real example of the downside peer-momentum graph for fig0.
peer-method-example:
	cd backend && ../$(PY) peer_method_example.py

# Quarterly graph snapshots for the interactive /lead-lag page.
lead-lag-explorer:
	cd backend && ../$(PY) lead_lag_explorer.py

# Presentation figure for the peer-momentum gap-filler comparison.
presentation-figures:
	cd backend && ../$(PY) presentation_figures.py

# Poster figures for the promising cross-asset graph signal.
poster-figures:
	cd backend && ../$(PY) method_menu.py
	cd backend && ../$(PY) poster_figures.py --theme magma

# Long-history cross-asset data + pre-registered novelty tests.
novelty-data:
	cd backend && ../$(PY) novelty_data.py --refresh

novelty-lab:
	cd backend && ../$(PY) novelty_lab.py

# Event-sleeve variants around the GSB-2 rebound basket.
event-lab:
	cd backend && ../$(PY) event_lab.py

# Portfolio-level sleeve, sizing and forward-ledger experiments.
sleeve-lab:
	cd backend && ../$(PY) sleeve_lab.py

# Verification battery for the sleeve-momentum switch.
switch-verify:
	cd backend && ../$(PY) switch_verify.py

# Current GSB-2 + momentum/peer method state and leg picks (buy response).
method-current:
	cd backend && ../$(PY) method_current.py

# Recent-tranche, benchmark, factor and capacity audit.
competitive-audit:
	cd backend && ../$(PY) competitive_audit.py

# Dashboard forward-test tracker and research visuals.
forward-tracker:
	cd backend && ../$(PY) forward_tracker.py

# Independent OOS, factor, reality-check and improvement tests.
robustness-lab:
	cd backend && ../$(PY) robustness_lab.py

# Rebuild the top-100 cohort sensitivity grid.
peer-100:
	cd backend && ../$(PY) peer_100.py

# Risk-scaled production v2 report.
production-v2:
	cd backend && ../$(PY) production_v2.py

# No-leverage method menu for the dashboard and poster.
method-menu:
	cd backend && ../$(PY) method_menu.py

# Formal multiple testing + top-100 cohort replication for production v2.
v2-multiple-testing:
	cd backend && ../$(PY) v2_multiple_testing.py
