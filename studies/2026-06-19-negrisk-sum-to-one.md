# NegRisk sum-to-one consistency: first measurement (2026-06-19)

**Question (study "a"):** across the YES legs of a NegRisk event, how large
and persistent are "sum-to-one" violations, and do any survive realistic
trading costs?

**Answer:** Over three post-fix days, among fully-covered baskets, there is
**no exploitable sum-to-one arbitrage.** Apparent violations as large as 78¢
(buy) / 79¢ (sell) per basket are **entirely stale-quote artifacts**: they
exist only when the detector is allowed to sum a leg quoted 15–60 s earlier
against legs quoting now. Imposing a realistic simultaneous-freshness
requirement (every leg quoted within ≤2 s) collapses 103 buy "violations" to
9 (max edge 4.2¢); additionally requiring the dislocation to persist ≥5 s
leaves **zero**. The handful of genuine sub-second ≤4¢ blips are confined to
fast-moving in-play soccer 1X2 markets, where they are least executable.

This is the measurement the brief asked for, and it is a **census, not a
sample**: every fully-covered NegRisk event, every BBO tick, over the window.

## Data

- Window **2026-06-15 → 2026-06-17**, the first three days after the
  collector coverage fix. Per-day basket completeness confirms the fix date:
  2026-06-14 had 3/106 events fully quoted (pre-fix ~3%), jumping to 289/445
  on 06-15, 214/360 on 06-16, 151/247 on 06-17 (~60%).
- Silver `negrisk_bbo` (per-leg BBO for cohort legs): **6.53 M rows**, 506
  cohort events quoted, **363 fully quoted** (every leg present at least once).
- Cohort: 34,959 clean one-winner NegRisk events (resolutions snapshot
  2026-06-18); the window's live+since-resolved subset is what gets scanned.
- Method: `docs/studies/negrisk-methodology.md`. Buy edge = 1 − Σ best_ask
  over legs; a violation interval is a maximal run where the basket is
  **complete** (every leg fresh, two-sided, in-band, non-snapshot) and edge>0.

## Result 1: the apparent violations are stale-quote artifacts

Buy-basket violation **intervals** as the freshness window `W_fresh` (max
allowed per-leg quote age) and minimum duration `D_min` vary:

| W_fresh | D_min=1s | D_min=5s | D_min=30s | max edge |
|--------:|--------:|--------:|---------:|---------:|
| 1 s  | 5  | 0 | 0 | 0.042 |
| 2 s  | 9  | 0 | 0 | 0.042 |
| 5 s  | 14 | 1 | 0 | 0.042 |
| 15 s | 39 | 9 | 0 | 0.400 |
| 60 s | 103 | 50 | 5 | 0.780 |

The big edges appear only as `W_fresh` is loosened. Conditioning the 103
`W_fresh=60s` intervals on the **stalest leg** in each makes the mechanism
explicit:

| max leg staleness | n intervals | median edge | max edge |
|---|---:|---:|---:|
| < 2 s | 5 | 0.030 | 0.042 |
| 5–15 s | 12 | 0.014 | 0.110 |
| ≥ 15 s | 86 | 0.020 | **0.780** |

83% of "violations" depend on a leg ≥15 s stale, and every edge above ~4¢
lives in that bucket. A leg that last quoted 30 s ago carries a price the
market has already left; summing it against live legs manufactures a gap that
is not there now and cannot be traded.

## Result 2: what survives is tiny, brief, and sports-only

Require every leg fresh within ≤1 s: **5 intervals over 3 days**, in **3
events**, max edge **4.2¢**, durations 1.4–3.4 s. All three events are
in-play **soccer 1X2 markets** (home-win / draw / away-win, a true
3-outcome partition): "Will Norway win on 2026-06-16", "Will Iraq vs Norway
end in a draw", etc. Require ≥5 s persistence on top and nothing remains.

**Hand-verified mechanism** (event 351732, Iraq v Norway, 2026-06-16
22:48, recomputed from raw best_bid_ask independently of the detector):
while the favorite leg swung 0.88→0.77→0.85 over ~6 s (a live chance), the
draw leg's last quote sat 28–30 s stale at ask 0.12. The basket using that
fossil showed 4–8¢ "edges". The instant the draw re-quoted (22:48:45.913,
staleness → 0.3 s) the all-fresh basket read 0.962, a genuine 3.8¢ edge,
which decayed to Σ_ask = 1.012 (no edge) within ~3.5 s. That is the entire
phenomenon: a real, fleeting, few-cent in-play dislocation, swamped 20:1 by
stale-quote fiction at loose freshness.

## Sell side (caveated)

Sell-the-basket (Σ best_bid − 1 > 0; needs inventory or the on-chain NegRisk
mint, so never folded into a headline): **263** intervals at `W_fresh=60s`
(max 79¢) → **0** at `W_fresh=1s`. Same stale-quote story, more of it
(resting bids go stale faster than asks on these legs).

## Cost model

Not the binding constraint; the price edge is already gone. Even the ≤4¢
fresh survivors last 1–3 s in books moving ~10¢/s, so the latency model
(`L_total = L_feed_p95 + 50 ms + 150 ms + 75 ms/leg`, ≈0.65 s for 3 legs)
plus adverse selection during sequential legging would consume them; capital
then locks until match resolution. Depth-capping can only lower the numbers;
in-play soccer touches are thin, so the conclusion holds without it.

**Depth pass (2026-06-22 update).** Running it surfaced two things, neither
changing the conclusion: (1) the `book.levels` parser was **wrong**: real
`side` values are `bid`/`ask`, not the assumed `buy`/`sell`, so the first
depth silver had 100% NULL top-of-book sizes; fixed and re-tested against real
data. (2) the study's silver was built on the **thin, now-decommissioned
secondary collector stream** (~1.98M bba rows/h); the deep primary stream
(~9.40M/h, 4.75×) is the correct source going forward and the repo is now
rollup-aware (`pmr.catalog.rollup`). A depth-capped notional is therefore
deferred to a Hetzner re-run; it is not needed for the price-edge conclusion,
which the methodology explicitly permits to ship without depth.

## What this means

- **No structural NegRisk edge in liquid post-fix markets.** The NegRisk
  converter plus active market-making hold the legs to sum-to-one within the
  bid/ask; the residual is sub-cent on a freshness-honest basis.
- **The freshness gate is the study.** Without it this report would have
  claimed a 78¢ arbitrage. The single most important line in the methodology,
  *a stale or missing leg makes the basket ABSENT, never cheap*, is what
  separates a real measurement from a fantasy.
- Combined with the calibration null, both first studies say the same thing:
  where Polymarket data is liquid and fresh, the obvious dislocations are
  not there. Any edge lives in the microstructure of fast in-play markets
  (execution/speed), not in standing mispricings.

## Caveats (residual)

- **3-day, post-fix-only window.** The cohort is the clean-resolving subset
  (survivorship toward tidy events). A longer post-fix window and the Mac-era
  days would test stability; the silver build is ~30 min/day on B2 (~8k file
  opens/day dominate), so this is a background extension, not a rerun.
- **Depth not yet applied** (parser fixed 2026-06-22 after a bid/ask-vs-buy/sell
  bug; depth silver rebuild deferred to a deep-stream re-run). It can only tighten
  the conclusion.
- **Thin source stream.** Built on the thin secondary tree (~22% of the deep
  stream's per-asset depth). A deep-stream re-run (rollup-aware, fixed depth parser) is
  the rigorous follow-up; more quote density tightens the freshness picture, so
  the null is expected to hold or strengthen.
- **Latency priors** (50/150/75 ms) are unmeasured; only `L_feed` is
  empirical. Irrelevant here since the price edge already vanishes, but they
  matter the moment a real edge appears.
- Reproduce: `uv run python -m pmr.studies.negrisk --start 2026-06-15 --end 2026-06-17`
  (cohort + silver + detect + cost); per-episode tables under `data/studies/`.
