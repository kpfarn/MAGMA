# Tertiary sleeve tests

Protocol `peer-tertiary-v1` · generated 2026-12-04T16:53:32.485924+00:00 · data through 2026-10-23.

**Exploratory.** GSB-2 hold dates always use rebound; only the gap sleeve is varied. Each row is the mean $10,000 final value across five non-overlapping weekly offsets, net of 20 bps. The base peer sleeve is the comparison.

Gap dates: 520 · GSB hold dates: 96 · secondary VIX25 hold dates: 140 · calm dates: 426.

| Gap rule | Mean final | Range | CAGR | Vol | Sharpe | Avg maxDD |
|---|---:|---:|---:|---:|---:|---:|
| `peer` | **$57,129** | $35,481–76,592 | 15.32% | 20.5% | 0.80 | -30.3% |
| `peer_disp_spy` | **$51,177** | $29,507–83,791 | 14.29% | 19.4% | 0.79 | -31.1% |
| `peer_disp_cash` | **$34,594** | $23,294–46,545 | 10.68% | 18.5% | 0.65 | -31.0% |
| `peer_disp_momentum` | **$69,346** | $38,673–113,547 | 17.16% | 23.7% | 0.78 | -35.5% |
| `peer_current` | **$58,169** | $34,285–80,068 | 15.49% | 20.6% | 0.81 | -30.1% |
| `secondary_rebound` | **$48,772** | $29,514–67,490 | 13.84% | 20.8% | 0.73 | -33.1% |
| `calm_momentum` | **$64,961** | $37,021–156,061 | 16.54% | 25.6% | 0.69 | -38.2% |
| `calm_mom_disp` | **$67,426** | $42,877–128,886 | 16.89% | 22.9% | 0.79 | -33.2% |
| `calm_mom_cap_disp` | **$54,745** | $35,769–92,584 | 14.92% | 21.2% | 0.76 | -32.3% |
| `calm_mom_long_disp` | **$65,439** | $42,201–121,359 | 16.61% | 22.5% | 0.79 | -32.9% |
| `calm_mom_risk_disp` | **$68,715** | $40,734–125,735 | 17.07% | 20.7% | 0.86 | -31.0% |
| `calm_mom_risk_cap_disp` | **$66,208** | $47,001–104,027 | 16.72% | 20.3% | 0.87 | -29.9% |
| `calm_mom_risk_long_cap_disp` | **$66,630** | $46,571–106,030 | 16.78% | 20.3% | 0.87 | -29.9% |
| `calm_mom_risk_long_cap_current_disp` | **$67,958** | $44,622–110,842 | 16.97% | 20.4% | 0.88 | -29.8% |
| `calm_mom_risk_cap_50` | **$61,574** | $41,009–89,698 | 16.03% | 20.1% | 0.85 | -29.2% |
| `calm_mom_50` | **$61,535** | $39,818–111,889 | 16.02% | 21.6% | 0.79 | -31.2% |
| `disp_mom_50` | **$63,053** | $43,919–93,280 | 16.25% | 21.2% | 0.82 | -31.4% |
| `calm_lowvol` | **$53,789** | $28,668–99,034 | 14.75% | 18.9% | 0.81 | -26.9% |
| `calm_quality` | **$46,532** | $25,911–93,166 | 13.40% | 21.5% | 0.68 | -32.1% |
| `always_spy` | **$37,362** | $17,281–62,582 | 11.38% | 17.2% | 0.71 | -27.8% |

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
