# Sector ETF exposure graph v1

**Run:** `make sector-etf-graph-v1`  
**Report:** `data/demo/sector_etf_graph_v1.md`  
**Protocol:** `sector-etf-exposure-graph-v1`

This stock-picking experiment adds market/sector ETF nodes (`SPY` and the eleven
SPDR sector ETFs). At each point-in-time fold, a ridge model estimates positive
ETF return exposures for each eligible stock from the trailing 126 sessions.
Those exposures create ETF→stock links; a top-three stock projection supplies
peer features. Trailing ETF momentum, relative sector momentum, peer residual
momentum, and factor-fit features enter the same baseline-plus-residual stack
used in v3. No current sector classification is backfilled into history.

Adjusted ETF closes are downloaded from Yahoo Finance and saved with provenance
under `data/external/`. ETF observations are aligned to the stock panel and
features stop at each fold's date. Sector ETFs overlap with their constituents,
so these are external sector context nodes, not independent supplier/customer
links.

## Result

On 128 walk-forward folds, the sector graph did not improve stock selection over
the matched baseline-only control:

- Development graph increment: **−0.45%/month** (95% CI −0.82% to −0.10%).
- Validation graph increment: **+0.24%/month**, but noisy (95% CI −0.55% to +1.04%).
- Holdout graph increment: **−0.79%/month** (95% CI −1.21% to −0.40%; one-sided p for a positive increment `1.000`).
- All folds: **−0.41%/month** (95% CI −0.73% to −0.07%).

The raw sector-exposure-momentum score was especially poor on holdout: **−3.01%/
month versus the matched baseline**. The learned graph stack's holdout portfolio
had 39.88% net CAGR and 1.25 Sharpe versus the baseline's 52.76% and 1.47. These
are retrospective diagnostics on an inspected period, not a clean test or
investment recommendation. No prospective sector-graph ledger was started.
