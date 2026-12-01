# SPY 200-day regime-switch portfolio

**Run:** `make regime-switch`  
**Report:** `data/demo/regime_switch.md`  
**Protocol:** `spy-200d-momentum-lowvol-switch-v1`

The fixed rule selects the top-20 126-day momentum basket when SPY is above its
trailing 200-session moving average; otherwise it selects the top-20 low-volatility
basket. The rule remains fully invested and pays the same long-side turnover
costs as the always-on momentum comparator.

## Result

On 128 PIT folds, the regime switch underperformed momentum by `-0.24%/month`
across all folds (95% CI `-0.51%` to `-0.02%`, one-sided p for an improvement
`0.967`) and by `-0.47%/month` on holdout (95% CI `-1.24%` to `0.00%`, p+
`0.937`). The strategy was risk-on for 30 of 33 holdout folds, so the gate did
little during that period. It is not a better stock-selection strategy.

The holdout's standalone low-downside-frequency basket had higher CAGR and Sharpe
than momentum, but its paired return difference versus momentum was only
`+0.08%/month` (95% CI `-0.75%` to `+0.94%`, p+ `0.437`). Treat that as a
risk-profile observation, not an established return edge.

This fixed rule uses no graph and does not rescue the graph hypothesis. All
historical periods have been inspected across prior experiments; this report is
exploratory, not a blind validation.
