# Soccer forecasting / cross-venue: first result (2026-06-25)

**Question:** does Polymarket misprice soccer relative to the sharp sportsbook/
exchange closing line? Two theses: (A) **forecasting alpha**: is the book a
better forecast than the PM price, so fading PM toward it pays? (B) **cross-venue
arb**: does PM disagree with the book enough to lock a profit after both vigs?

**Answer (pre-match 1X2): no to both.** Polymarket's pre-match soccer prices are
**as sharp as the Pinnacle/Betfair closing line and well-calibrated**; the
PM↔book gap is a median **0.7¢** and never covers costs. No forecasting edge,
no arb. The only untested corners are **in-play** and **non-1X2** markets.

## Data & method

- **Matched sample: 2,759 PM soccer matches** linked to football-data.co.uk
  sharp odds (subset team-token match on date±1 + alias map), validated at
  **99.96% outcome agreement** (1 mismatch = a postponed game). Leagues: EPL
  606, Championship 431, Serie A 394, La Liga 281, Ligue 1 214, Eredivisie 210,
  Portugal 196, Bundesliga 190, Ligue 2 160, League One 77.
- **Sharp line:** football-data closing 1X2, de-vigged to probabilities;
  Pinnacle where present (~49%), else market-average. (`scripts/build_football_odds.py`)
- **PM price:** last YES trade per leg **before kickoff − 1h** (data-api trades;
  `scripts/fetch_soccer_close.py`). The first naive pass used the *last* trade =
  the **settled** price (look-ahead bug: PM Brier 0.02, "knew" the outcome);
  using the genuine pre-match price is the fix. Events kept only when all three
  legs (home/draw/away) have a real pre-match trade → **1,605 usable events**
  (the ~1,150 dropped are high-volume legs whose fetched page was post-kickoff;
  they are the *most* liquid/efficient, so dropping them can only bias toward
  finding alpha, and none appears).

## Result

**Forecast quality (summed 1X2 Brier, lower = better):**

| | PM | sharp |
|---|---|---|
| overall | **0.5864** | 0.5872 |

Tied; PM is *marginally* better. By league, PM "wins" 5 of 9 and the book 4;
every gap is ~0.001–0.01, i.e. noise. No league where the sharp line beats PM.

**PM calibration** (pm prob bucket → realized win rate, 4,815 legs): on the
diagonal; 0.16→0.14, 0.26→0.25, 0.34→0.35, 0.44→0.46, 0.55→0.51, 0.64→0.70,
0.74→0.73, 0.83→0.92. PM prices are honest probabilities.

**Fade-PM-toward-sharp EV** (buy a PM leg when sharp_p − pm_p > threshold):

| threshold | n bets | win rate | mean entry | gross EV | net @2¢ |
|---|---|---|---|---|---|
| > 0 | 2,403 | 0.309 | 0.309 | **−0.0001** | −0.020 |
| > 2¢ | 284 | 0.289 | 0.318 | −0.029 | −0.049 |
| > 5¢ | 15 | 0.267 | 0.313 | −0.047 | −0.067 |

Gross EV ≈ 0 at threshold 0 and gets **worse** as the disagreement grows, i.e.
when PM and the book differ, PM is right at least as often. Negative after any
spread cost.

**Cross-venue gap** |pm − sharp| per leg: median **0.0070**, p90 0.021, p99
0.044; only 0.6% of legs > 5¢, 0.1% > 10¢. Covering PM's ~2¢ spread + the book's
vig (Pinnacle 3.3% / Avg 5.7%) needs a far larger gap than exists → **no
after-vig arb**.

## Verdict & caveats

Pre-match 1X2 Polymarket soccer is **efficient vs the sharpest external lines**,
the ninth null in this project, now extended from PM-internal microstructure to
PM-vs-the-outside-world. It also says something positive: **PM is a genuinely
sharp forecast** (ties Pinnacle's closing line), which is itself a reusable fact.

Honest limits / what's NOT closed:
- **Timing:** PM price is ~1h pre-kickoff vs the book's at-kickoff close; PM is
  slightly *staler* yet still ties, which strengthens the null, but it is not a
  perfectly simultaneous comparison.
- **In-play / live** is untested and is the one place PM and books plausibly
  diverge (both move fast on goals; PM's live liquidity is thinner). This needs
  live odds capture (the-odds-api / Betfair; see `CROSSVENUE_SOURCES.md`).
- **Non-1X2 markets** (over/under, props, correct score, outrights) untested;
  retail-skewed market types are where mispricing, if any, would hide.
- 1,605 events, mostly 2025-26; sharp reference mixes Pinnacle/Avg.

## Reproduce

`scripts/build_football_odds.py` → `scripts/build_pm_soccer.py` →
`scripts/match_soccer.py` → `scripts/fetch_soccer_close.py` →
`scripts/forecast_ev.py`. Artifacts under `data/external/` and
`data/scratch/forecast/`.

## Addendum 2026-06-28: non-1X2 (O/U) via football-data is infeasible

Tried extending the cross-venue test to Over/Under 2.5 totals. PM's O/U markets
are dominated by **Champions League / World Cup** fixtures (Juventus–Dortmund,
Bilbao–Arsenal, Ajax–Inter, …); football-data covers only **domestic leagues**,
so only **11 of ~8,200 PM O/U 2.5 soccer markets** join. The sharp-O/U path for
PM's marquee-competition totals needs the-odds-api/Betfair (all competitions),
not football-data. Pivoted to a **PM-only totals calibration** (PM's over/under resolution is its
own ground truth).

**Result: PM totals are calibrated too (no retail 'overs' skew).** 4,233
low-volume ($1k–$40k, full-history-reachable, retail-skewed) O/U 2.5 markets;
Over-token price 3–6 h before resolution vs realized over. At those pre-match
horizons (large n) the price is on the diagonal; residuals ≤2.2¢ in every
populated bucket:

| over price | realized | n |
|---|---|---|
| 0.30–0.40 | 0.355 | 361 |
| 0.40–0.50 | 0.447 | 1127 |
| 0.50–0.60 | 0.568 | 1210 |
| 0.60–0.70 | 0.642 | 720 |
| 0.70–0.80 | 0.738 | 164 |

Overall priced 0.521 vs realized 0.527 (+0.6%). Only tiny-n extreme buckets
(n=3–8) deviate (noise). A faint "overs slightly rich" hint appears only at a
12 h horizon (well pre-line-formation, sparse) and is gone by 3–6 h. **No
exploitable totals mispricing**, even in the thin retail tail.

## Overall verdict: forecasting/cross-venue is null across every corner

- **Pre-match 1X2:** PM ties the Pinnacle/Betfair closing line (Brier 0.586 vs
  0.587), gap median 0.7¢; no alpha, no arb.
- **In-play (pilot):** PM tracks the sharp line to ~0.9% and forecasts as well
  (Brier 0.060 vs 0.062); only a faint, unproven sharp-leads-PM-~60 s hint.
- **Totals (O/U 2.5), incl. thin retail markets:** calibrated.

Polymarket soccer is efficient everywhere measured. The single unsettled thread
is the in-play lead-lag, which needs tick-level capture + many matches and, even
if real, is sub-1% (likely untradable). Data-source reality confirmed: the
data-api 3,000-offset cap censors pre-match prices for liquid markets (use the
low-volume tail or the tick archive); football-data covers only domestic leagues
(PM totals/spreads are CL/WC).
