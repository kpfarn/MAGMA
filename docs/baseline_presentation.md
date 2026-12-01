# Baseline research presentation

**Thesis:** the timing leg is the durable part; stock selection works mainly
when the timing leg fires; the gap-filler is a weak, disciplined lead-lag
extension, not a validated alpha.

This is the presentation version **without the forward ledger**. The ledger is
a next step, not a result you need to show.

---

## 1. The method in one slide

At each weekly decision date:

1. **Timing — GSB-2.** Build a 15-node cross-asset graph (SPY, nine sector
   ETFs, HYG, LQD, TLT, GLD, UUP). Compute the 126-session absorption ratio
   (first principal component share). Stress is on when absorption is in its
   trailing top decile, or VIX ≥ 30.
2. **Trigger.** Wait for SPY to close back above its 20-day average. Buy at the
   next close.
3. **Stock selection inside a GSB-2 hold.** Buy the top-10 **rebound** names:
   84-session reversal + 84-session drawdown, restricted to names above their
   20-day average.
4. **Gap filler outside a GSB-2 hold.** Buy the top-10 **downside peer
   momentum** names (definition below).
5. **Hold 21 sessions. Costs: 20 bps round trip.**

The baseline version (what you can defend without the forward test) uses
**cash** outside the GSB-2 hold. The extension replaces that cash sleeve with
peer momentum.

**Production candidate (fig2): the risk-scaled sleeve switch.** On gap dates,
compare the trailing two-period returns of the peer sleeve and the final
risk-adjusted momentum sleeve, and hold the stronger one with a 0.5% margin.
Apply an 18% volatility target with no leverage. GSB event dates always keep
rebound. It is not forward-tested; present it as the active tier next to the
final sleeve and SPY.

### Peer-momentum definition

- Use 126 sessions of daily returns.
- Build a directed lead-lag graph only from **leader down days**.
- Edge `leader → follower` when the leader’s down-day return predicts the
  follower’s next 1–3 day return: residualized returns, `t > 2.5`, top-3
  outgoing edges, `lead > reverse + 0.05`.
- Score each stock by the **leader-weighted average of its leaders’ 21-session
  returns**.
- Buy the top 10. Ties are broken by seeded jitter; isolated nodes are excluded.

---

## 2. Slide-by-slide outline

### Slide 1 — Title and thesis
**A timing-first equity method: stress entry, rebound selection, and a lead-lag
gap filler**

One line: *The timing leg is the durable part. The stock leg is
event-conditional. The gap filler is a weak but disciplined lead-lag sign.*

Do not open with the forward ledger. It is not a result yet.

### Slide 2 — Problem and data
- Point-in-time S&P 500 membership, quarterly snapshots expanded to daily.
- 821 canonical assets, 629 priceable.
- Weekly rebalance grid; 21-session holds; 20 bps round trip.
- Unpriceable exits charged as total losses; this is a sensitivity overlay, not
  recovered delisting prices.
- Development 2014–2021, validation 2022–2023, holdout 2024–2026. The holdout
  has been inspected by earlier protocols, so it is not a blind test.

### Slide 3 — Timing leg: GSB-2
- 62 signals, 2007–2026.
- 252-session mean **+22.0%**, gross hit **100%**.
- Excess over the unconditional same-window return: **+9.6%**.
- Conservative non-overlapping sample: 8 signals, **+16.5% mean**, t **5.87**.
- 63-session horizon is weaker: +5.8% mean, +2.9% excess, interval includes zero.
- Interpretation: a **cash-deployment / medium-term buy** signal, not a
  stand-alone in/out strategy.

Use the timing figures:
`docs/figures/fig1_method.png`, `fig3_robustness.png`.
`fig0_method.png` explains how peer momentum is built, and `fig2_result.png`
is the combined GSB+peer result; both belong with the gap-filler slide.

### Slide 4 — Stock leg at GSB-2 events: rebound
- 35 signals since 2014-08; six independent episodes.
- 21-session basket **+5.11%** vs SPY **+1.56%** and equal-weight **+2.39%**.
- Excess vs SPY **+3.55%**, vs equal-weight **+2.72%**; episode t **5.24**.
- Per-name hit: 63% beat equal-weight, 66% beat SPY.
- Splits vs SPY: development **+3.81%**, validation **+4.42%**, holdout
  **+1.18%**.
- The reversal score is event-conditional: IC ≈ +0.02 unconditionally, +0.15 on
  GSB-2 dates.
- Caveat: tactical 21-session basket, not a permanent factor; holdout is
  smaller.

### Slide 5 — Gap filler: what did not work, and what did
- The original lead-lag PageRank did not survive as a gap filler:
  +0.16%/mo selection, CI −0.26 to +0.55; holdout +0.10%.
- **Methodological catch:** the first re-search appeared to find
  `reverse_pagerank`, but PageRank had many exact ties; the top-10 was falling
  back to the first names in the dollar-volume-sorted universe. That was a
  mega-cap/liquidity portfolio, not a lagger portfolio. The fix was seeded
  jitter, isolated-node exclusion, and reporting the basket’s dollar-volume
  percentile and beta.
- After the fix, the surviving definition is **downside peer momentum**.

| Test | Result |
|---|---:|
| Development / validation / holdout | +0.17 / +0.69 / +0.83 % |
| Pooled 21d excess | +0.40%, t 1.30 |
| Cross-sectional IC | +0.014, t **3.24** |
| Dollar-volume percentile | 0.50 (not a size/liquidity bet) |
| Beta | 1.01 |
| At 50 bps round trip | +0.11%/mo |
| vs random-10 | +0.69%, CI +0.18 to +1.14 |
| Shuffled-score placebo | −0.16% |
| Own-momentum control | −0.20% |

Config check: base `126/3/3` and `top_k=5` are positive in all splits; the
long and short windows are weaker; `lag=2` is positive in all splits but fails
50 bps.

![how peer momentum is built](figures/fig0_method.png)

![How the Methods Perform on a Market Slice](figures/fig2_result.png)

![peer gap filler](figures/fig4_peer_gap.png)

### Slide 6 — Head-to-head and limitations
**Existing method:** rebound inside the GSB-2 hold, cash otherwise.

| Method | Mean / 21d | Dev / Val / Hold | t |
|---|---:|---:|---:|
| Existing | +0.14% | +0.08 / +0.45 / +0.09 | 0.69 |
| Plus peer gap | +0.45% | +0.24 / +0.80 / +0.77 | 1.31 |
| Random gap | −0.16% | — | — |
| Shuffled gap | −0.04% | — | — |

Paired improvement over the existing method: **+0.31%**, 95% CI **+0.00 to
+0.63** — borderline; the lower bound is essentially zero.

Limitations to say out loud:
- Retrospective; the holdout has been inspected.
- The gap-filler improvement is a **weak sign**, not a validated effect.
- Config-sensitive; the long/short windows are weaker.
- At GSB events, peer momentum is not better than rebound; it is a gap-filler
  only.
- Costs are modeled at 20 bps; the 50 bps check is a stress test.

**Tertiary overlay (exploratory).** In calm uptrends with low peer-score
dispersion, use 126-21 momentum divided by 63-day volatility, with a 252-session
history requirement and max two names per sector; otherwise keep peer. On
$10,000 the final is **$71.2k** versus **$57.7k** for same-panel peer, with
vol 21.1%, Sharpe 0.87 and avg maxDD −29.4% (peer: 21.1%, 0.79, −30.2%).
Without 2026 the final is $69.9k; without 2025–26 it is $68.4k. The raw plain
momentum version was $70.9k, but its 2026 picks were 8/10
memory/semiconductors; capping plain momentum dropped it to $58.1k.
Risk-adjusting first is what retains the gain without the concentration. This
is still exploratory, not a validated alpha.

### Slide 7 — Next step
One bullet only:

> The next step is a prospective, append-only forward ledger that records the
> combined rule and settles each 21-session basket. It is not part of this
> baseline result.

Do not show the seed row or the 11/24 picks unless asked.

---

## 3. One-paragraph abstract

> This project studies a timing-first equity method. The timing leg is a
> cross-asset stress rule (GSB-2) that buys after systemic stress and a
> reclaim of the 20-day average. Inside those windows, an event-conditional
> reversal basket (84-session reversal plus drawdown, above the 20-day average)
> has been the strongest stock expression. The gap between windows is the hard
> part. A corrected lead-lag search finds a weak, economically interpretable
> sign: on a graph conditioned on leader down days, buying stocks whose leaders
> had strong 21-session returns is positive in development, validation and
> holdout, has a cross-sectional IC of +0.014 (t 3.24), survives 50 bps, and is
> not a size or beta exposure. It beats random and shuffled-score controls, but
> its improvement over the existing cash-between-signals method is borderline.
> The honest conclusion is a disciplined weak signal, not a validated alpha.

---

## 4. Likely questions

**“Is the gap filler validated?”**
No. It is positive in all splits, has a significant IC, and beats placebos,
but the direct improvement over the existing method has a CI lower bound of
about zero. It is a promising sign.

**“Why not present the forward test?”**
It has no settled observations yet. The first entry is the next session after
the latest close; settlement is 21 sessions later. Showing a seed row would
invite the wrong question.

**“What is novel?”**
Not coskew and not PageRank itself. The novel parts are the timing-first
pairing, the event-conditional rebound selection, the corrected lead-lag
gap-filler definition, and the sleeve-momentum switch. The switch is a general
short-horizon side-allocation rule, not a peer-specific signal; it passes the
deflated-Sharpe and bootstrap checks in-sample but is not forward-tested. The
tie/liquidity artifact is also a useful methodological finding.

**“Why does the lead-lag graph work now?”**
It probably does not “work” in a strong sense. The signal is a weak leader
spillover conditioned on down days; it is config-sensitive and should be
forward-tested.

**“What should I emphasize?”**
Timing is the durable result. Stock selection is event-conditional. The gap
filler is a disciplined search that found a weak sign after correcting a real
artifact.

---

## 5. What not to present

- The forward ledger, seed row, current picks, or settlement table.
- The internal 11/06 vs 11/25 date discussion.
- The failed Stage-A `reverse_pagerank` numbers as a result. If you want to
  mention them, present them as the artifact/correction story.
- The full 187-definition search table. Put it in backup; show only the
  surviving definition and the placebo/random controls.

---

## 6. Backup material

Keep in an appendix or backup slides:

- `data/demo/lead_lag_redefine.md` — 5 directions × 18 scores, corrected.
- `data/demo/lead_lag_peer_robust.md` — 6 configs, placebos, own-momentum.
- `data/demo/peer_vs_existing.md` — direct comparison.
- `data/demo/buy_screener.md` — GSB-2 + rebound background.
- `backend/GRAPH_BUY_PROTOCOL_V2.md` — frozen timing protocol.
- `backend/BUY_SCREENER_PROTOCOL.md` — stock-leg protocol.
- `data/demo/peer_replay_2026-10-09.md` — October replay. **Do not present as
  validation.** Only three 21-session baskets settled; mean −0.35% versus cash,
  2 of 3 positive. It is a sanity check and is too small to matter.
