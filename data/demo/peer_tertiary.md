# Tertiary sleeve tests

Protocol `peer-tertiary-v1` · generated 2026-11-27T15:39:34.338313+00:00 · data through 2026-10-02.

**Exploratory.** GSB-2 hold dates always use rebound; only the gap sleeve is varied. Each row is the mean $10,000 final value across five non-overlapping weekly offsets, net of 20 bps. The base peer sleeve is the comparison.

Gap dates: 517 · GSB hold dates: 96 · secondary VIX25 hold dates: 140 · calm dates: 423.

| Gap rule | Mean final | Range | CAGR | Vol | Sharpe | Avg maxDD |
|---|---:|---:|---:|---:|---:|---:|
| `peer` | **$57,306** | $35,748–81,286 | 15.43% | 21.1% | 0.79 | -29.7% |
| `peer_disp_spy` | **$50,879** | $33,325–83,219 | 14.30% | 19.9% | 0.77 | -30.2% |
| `peer_disp_cash` | **$33,865** | $23,509–48,082 | 10.54% | 19.0% | 0.63 | -32.2% |
| `peer_disp_momentum` | **$67,625** | $44,226–98,627 | 17.01% | 23.9% | 0.77 | -35.6% |
| `peer_current` | **$57,664** | $37,710–80,089 | 15.48% | 21.1% | 0.79 | -30.2% |
| `secondary_rebound` | **$49,441** | $29,708–63,999 | 14.03% | 21.1% | 0.73 | -31.3% |
| `calm_momentum` | **$70,004** | $47,238–139,179 | 17.34% | 26.0% | 0.73 | -36.5% |
| `calm_mom_disp` | **$70,908** | $47,046–122,554 | 17.46% | 23.0% | 0.81 | -32.7% |
| `calm_mom_cap_disp` | **$58,089** | $42,760–99,173 | 15.55% | 21.7% | 0.77 | -31.1% |
| `calm_mom_long_disp` | **$68,293** | $45,531–120,325 | 17.10% | 22.8% | 0.80 | -32.9% |
| `calm_mom_risk_disp` | **$73,008** | $47,441–135,410 | 17.75% | 21.2% | 0.87 | -30.4% |
| `calm_mom_risk_cap_disp` | **$69,899** | $48,660–122,271 | 17.33% | 21.0% | 0.87 | -29.3% |
| `calm_mom_risk_long_cap_disp` | **$70,155** | $48,237–124,598 | 17.36% | 21.0% | 0.86 | -29.3% |
| `calm_mom_risk_long_cap_current_disp` | **$71,156** | $50,121–129,186 | 17.50% | 21.1% | 0.87 | -29.4% |
| `calm_mom_risk_cap_50` | **$63,453** | $41,878–100,382 | 16.40% | 20.7% | 0.84 | -29.4% |
| `calm_mom_50` | **$65,014** | $43,954–108,957 | 16.63% | 22.2% | 0.80 | -30.8% |
| `disp_mom_50` | **$62,874** | $46,081–90,531 | 16.31% | 21.7% | 0.81 | -31.9% |
| `calm_lowvol` | **$53,567** | $27,526–89,532 | 14.79% | 19.5% | 0.79 | -27.4% |
| `calm_quality` | **$43,743** | $26,048–72,618 | 12.89% | 21.9% | 0.66 | -32.6% |
| `always_spy` | **$37,168** | $18,148–60,948 | 11.39% | 17.2% | 0.71 | -27.7% |

Definitions:

- `peer_disp_*`: peer only when its cross-sectional score dispersion is above its trailing 1-year median; otherwise SPY, cash, or calm momentum.
- `secondary_rebound`: rebound for 21 sessions after a VIX-25 GSB-2 signal; otherwise the base sleeve.
- `calm_*`: in calm uptrends (SPY > 200d and VIX < 20), use momentum, low volatility, or SEC quality instead of peer.
- `calm_mom_disp`: momentum only when calm **and** peer dispersion is below median; otherwise peer.
- `calm_mom_cap_disp`: same, but max two names per sector.
- `calm_mom_long_disp`: same, but require a full 252-session price history.
- `calm_mom_risk_disp`: same, but rank by 126-21 momentum divided by 63-session volatility.
- `calm_mom_risk_cap_disp`: risk-adjusted momentum plus max two names per sector.
- `calm_mom_risk_long_cap_disp`: risk-adjusted, sector-capped, and 252-session history required.
- `peer_current` / `calm_mom_risk_long_cap_current_disp`: same-panel version, recomputing the peer sleeve on the current repaired panel instead of using the cached pre-repair peer returns.
- `calm_mom_risk_cap_50`: half peer, half risk-adjusted/sector-capped momentum.
- `calm_mom_50` / `disp_mom_50`: half peer, half momentum under the calm or dispersion gate.

## Read

- The raw `calm_mom_disp` gain is real in the sample but **not robust**: $70,908 versus $57,306 for peer, and almost all of the incremental dollars come from late 2025 / 2026. In 2026-01 the momentum top-10 was dominated by memory and semiconductor names (SNDK, WDC, TER, STX, MU, GLW, INTC, LRCX), a single sector bet.
- **Sector cap (max two names per sector)** fixes that concentration: `calm_mom_cap_disp` falls to **$58,089**, essentially the peer baseline. Replacing 2026 with peer drops it to $54,885. The apparent vast improvement was a sector concentration, not broad cross-sectional alpha.
- A 252-session history filter still leaves $68,293, but it remains semiconductor-heavy. It is not a clean fix.
- Risk-adjusted momentum (126-21 return / 63-session vol) reaches **$73,008** with vol 21.2%, Sharpe 0.87 and avg maxDD −30.4%; without 2026 it is still $67,650.
- **Chosen method:** risk-adjusted, sector-capped, 252-session history, measured on the same-panel peer (`calm_mom_risk_long_cap_current_disp`). It keeps **$71,156** versus **$57,664** for same-panel peer, with vol 21.1%, Sharpe 0.87 and avg maxDD −29.4% (peer 21.1%, 0.79, −30.2%). Without 2026 it is $69,911; without 2025–26 it is $68,399. It avoids the raw sector concentration without giving up the broad gain, and it beats peer on return, Sharpe, and drawdown in-sample. The cached-panel version is $70,155 versus $57,306; the same-panel check is slightly stronger and removes the data-consistency objection.
- SPY, cash, low-vol and SEC-quality fallbacks do **not** increase the final dollars. The secondary VIX-25 rebound overlay also lowers it ($49,441).
- Bottom line: the honest final is **risk-adjusted + sector-capped + 252d history**, not raw momentum; it is still exploratory and needs the forward test.
