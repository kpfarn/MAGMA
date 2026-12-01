# SEC filing-quality stock selection v1

**Run:** `SEC_USER_AGENT='YourApp contact@example.edu' make sec-quality`  
**Report:** `data/demo/sec_quality_v1.md`  
**Fundamental cache:** `data/external/sec_annual_fundamentals_v1.json`

This experiment adds genuinely new, filing-dated information from the SEC EDGAR
CompanyFacts API. It extracts annual ROA, operating margin, cash flow/assets,
gross profit/assets, and revenue growth. A filing becomes eligible only on its
SEC `filed` date; observations older than 550 days are missing. The walk-forward
universe is unchanged, with neutral scores for companies missing fundamentals.
Average point-in-time coverage was 93.1% (median 94 of 100 stocks per fold).

The fixed quality score averages the available cross-sectional standardized
fundamental metrics. The blend gives standardized 126-day momentum and quality
equal 50% weights; no blend-weight search was run.

## Result

On the 33-fold inspected holdout, the 50/50 blend was essentially tied with
momentum: **−0.02%/month** paired difference (95% CI −0.42% to +0.41%, p+ 0.529).
Quality-only lagged momentum by **−0.40%/month** (p+ 0.736). It did have a
lower-volatility profile: net Sharpe **1.55** and max drawdown **−13.44%**, versus
**1.19** and **−20.52%** for momentum, but its CAGR was lower (**29.35% vs.
32.74%**). Style alpha t was only `0.24` and DSR `0.130`; this is not evidence of
an independent return edge.

The SEC facts were fetched for all 226 assets appearing in the cached folds and
reduced to compact annual records plus CIK mapping. Historical results remain
exploratory: the holdout was previously inspected, and the quality-only result
looks more like a risk/return tradeoff than superior stock selection. Do not
promote or trade from this report.
