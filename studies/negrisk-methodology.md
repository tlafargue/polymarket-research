# NegRisk Sum-to-One Violation Study: Authoritative Methodology Spec

**Repo:** the private research repo (Python/DuckDB over the
tick archive). **Study "a" in the brief.** Goal: *measure*
how large and persistent cross-market "sum-to-one" violations are across the
YES legs of a NegRisk event, and whether they survive realistic trading
costs. Measurement before prediction.

This spec is self-contained and merges three stances (false-positive hawk,
execution realist, implementation architect) into one coherent design. Where
they conflicted, the resolution is stated inline and recorded in §11.

All numbers below were **re-verified this session** against
`data/backfill/resolutions.parquet` and `polymarket-data/docs/SCHEMA.md`.

---

## 1. Framing and the two constraints (BUY leads)

A NegRisk event is a partition of N mutually-exclusive binary outcomes. Each
outcome is its own binary market with a YES token (`outcome_index = 0`) and a
NO token (`outcome_index = 1`). **Exactly one YES resolves to $1, the rest to
$0.** The YES legs of one event share an `event_id`; each leg's `asset_id` is
the token id and the join key into the `events` tick tree.

Two arbitrage constraints, evaluated per **event-instant** `(event_id, t)` on
the per-leg forward-filled BBO vector:

- **A. BUY-THE-BASKET (headline, cleanly executable).** `edge_buy(t) =
  1 − Σ_i best_ask_i(t)`. Positive ⇒ the set is under-priced: buy one YES
  share of every leg for < $1, hold to resolution, exactly one leg pays $1.
  Uses **asks** (you cross the spread to buy); already the pessimistic side.
  This is the defensible headline result.
- **B. SELL-THE-BASKET (reported separately, execution-caveated).**
  `edge_sell(t) = Σ_i best_bid_i(t) − 1`. Positive ⇒ over-priced set. Requires
  pre-existing inventory of every leg, or the on-chain NegRisk mint/convert
  mechanism. Reported in a **separate table** with `execution_caveat =
  'needs_inventory_or_mint'`, a larger on-chain latency floor (§7.5), and
  **never folded into the headline buy P&L**.

The validity gauntlet (§4–§6) and the detector (§7) apply symmetrically (swap
ask↔bid for B). Throughout, **"leg" = a YES token of a cohort event** = a row
with `neg_risk = TRUE AND outcome_index = 0`.

---

## 2. Cohort gate: eligibility from resolutions only (no archive read)

Build a one-time `negrisk_cohort` table from `resolutions.parquet` alone. This
decides which events have a *valid sum-to-one invariant and clean P&L ground
truth at all*; it touches no tick data.

**Verified this session** over `neg_risk = TRUE AND outcome_index = 0` legs
grouped by `event_id`:

| quantity | count |
|---|---|
| total NegRisk events | 33,938 |
| winner-sum = 1.0 (one winner) | 33,778 |
| winner-sum = 0.0 (voided) | 154 |
| winner-sum > 1.0 (anomalies: 1.0005, 1.0005, 1.0025, 1.5, 1.996, 2.031) | 6 |
| events containing a non-{0,1} (fractional) payout leg | **6; exactly the 6 anomalies** |
| events that sum to ~1.0 **yet** contain a fractional leg | **0** |
| clean cohort: `payout_known ∧ all payouts∈{0,1} ∧ winner_sum=1.0 ∧ n_legs≥2` | **33,677** |
| of the clean cohort, events containing any non-`resolved` leg | **0** |

**An event is ELIGIBLE iff, over its YES legs:**
1. `bool_and(payout_known) = TRUE` (resolution final and known).
2. `bool_and(payout IN (0.0, 1.0)) = TRUE` (every leg paid exactly $0 or $1).
3. `SUM(payout) = 1.0` (exactly one winner; drops the 154 voided and the 6
   anomalies).
4. `n_legs ≥ 2` (a 1-leg "partition" is degenerate; 20 such events exist).

**Conflict resolution (vs. false-positive-hawk proposal):** the hawk warned
that 0.5/0.5 split-resolved legs hide *inside* events that still sum to ~1.0,
making the all-binary check load-bearing. **This is empirically false here: 0
events sum to ~1.0 while containing a non-binary leg.** The 6 non-binary-leg
events are exactly the 6 sum-anomaly events, already removed by gate 3. We
**keep gate 2 as cheap defensive insurance** (it costs nothing and future
resolution snapshots may differ) but it is *not* the discriminating filter.

**Conflict resolution (UMA `resolved` status):** the hawk made
`uma_resolution_status='resolved'` a hard cohort gate. Verified: **all 33,677
clean-cohort events already have every leg `resolved`**: this gate removes 0
events. We therefore **do not** gate the cohort on it. Instead:
- The cohort is *by construction* the clean-resolving subset → this is a
  **survivorship caveat** (§10), not a per-event filter.
- `uma_resolution_status` is **carried through** to the output so disputed/
  proposed/settled strata can be reported separately (the verified tail is
  `disputed` 4, `requested` 4, `proposed` 1264, `settled` 196, NULL 5925;
  none of these terminal-non-clean events enter the cohort).

**Leg-count distribution (verified):** mode `n=3` (17,863 events), then **`n=11`
(6,502 events)**: the second-most-common count, materially affecting the
multi-leg cost model; then n=7 (1,908), n=17 (1,884); long tail to **147**.
Report a **2-leg vs n≥3 split** (94 two-leg events are economically
complementary pairs whose "arb" is just the binary spread; never pool them
with genuine multi-outcome baskets).

**Persist two artifacts (no B2 read):**
- `negrisk_cohort.parquet`: one row per eligible event with `n_legs`,
  `winner_sum`, `first_start = min(start_date)`, `last_resolved =
  max(resolved_at)`, `neg_risk_market_id`, leg-count-bucket.
- `negrisk_legs.parquet`: one row per `(event_id, asset_id)` for cohort events,
  carrying `winner = (payout = 1.0)`, `tick_size`, `resolved_at`, `start_date`.
  **This is the asset_id allow-list that drives every B2 scan**: we only ever
  read asset_ids belonging to a cohort event. Each event's `[first_start,
  last_resolved]` window is the **only** set of `date=` partitions touched for
  that event (an event resolved in 2024 must never trigger a 2026 partition
  scan).

---

## 3. Source stream, dedup, ordering (the canonical per-leg quote)

- **BBO source = `event_type = 'best_bid_ask'` only.** `best_bid`/`best_ask`
  (`DECIMAL(8,6)`) are populated only on these rows. Do **not** reconstruct BBO
  from `book.levels`: mixing two BBO derivations manufactures phantom crossed
  states at the seam. `book.levels` is used solely for the depth/fill model
  (§6.2), as-of joined, never assumed simultaneous with BBO.
- **Dedup before counting.** The archive is append-preserving; a reconnect
  redelivers the same BBO with a different `connection_id`. The SCHEMA
  `events_dedup` view is not yet used elsewhere in the repo, so inline it as
  `QUALIFY row_number() OVER (PARTITION BY asset_id, ts, best_bid, best_ask
  ORDER BY received_at, connection_id, seq) = 1`. This stops redelivered
  snapshots from creating a phantom edge flicker. (Known limitation G-028:
  genuine duplicates whose `received_at` differs survive this view.)
- **Ordering = `ts, received_at, seq`: NEVER `received_at` alone.** SCHEMA
  §"ts is NOT monotonic" documents `ts` running backwards in ~10% of rows;
  `received_at, seq` ordering is wrong ~10% of the time. The forward-fill (§7)
  must take the in-force quote as `max(ts) where ts ≤ τ`, tie-broken by
  `(received_at, seq)`: a later-arriving row carrying an *earlier* `ts` must
  not overwrite a fresher `ts` (guard the out-of-order LAG trap).
- Domain/sanity filter at read time: `best_bid IS NOT NULL AND best_ask IS NOT
  NULL AND best_ask >= best_bid` (drop crossed/garbage; locked `=` allowed).
  For constraint A require non-NULL `best_ask`; for B, non-NULL `best_bid`.

The canonical per-leg state at instant t is `(ask_i, bid_i, ts_i, is_snapshot_i,
connection_id_i)` where `ts_i` is the exchange time of the in-force BBO.

---

## 4. The per-leg validity gates (a basket is admissible only if EVERY leg passes)

A basket is admissible at t iff **every** leg is simultaneously USABLE at t. A
failing leg makes the basket **ABSENT (no observation)**, never "cheap"; never
substitute 1.0, the bid, or skip the leg.

### 4.1 Coverage gate (the data-hazard kill switch): enforced structurally
Until 2026-06-11 the collector captured only ~6% of subscribed assets
(oldest-first); now ~96%. **A leg absent from that day's archive is an
*unobserved* leg, not a low-priced one.** Summing the asks you *do* have on an
incomplete basket mechanically manufactures a fake buy-arb.

- **Structural enforcement:** at each instant, `basket_complete =
  (n_legs_present = n_legs_expected) AND NOT any_leg_unquoted`. The detector
  (§7) only forms violation intervals from `basket_complete` ticks → a basket
  missing any leg can **never** produce a violation. This is the single most
  important correctness gate.
- **Coverage-era partition.** Tag every event-day `coverage_era ∈ {pre_fix
  (≤2026-06-10), post_fix (≥2026-06-11)}`. **Headline = `post_fix` only.**
  `pre_fix` is a separate, explicitly-caveated panel quantifying the bug, never
  pooled. The catalog's local-archive window (2026-05-10→05-24) and cloud window
  (2026-06-04→present) both straddle the fix date, so apply the split across the
  source boundary regardless of which store served the rows.
- **Per-leg density floor.** Require each leg ≥ `N_min` `best_bid_ask` rows on
  the day (default `N_min = 10`, reported as sensitivity). A leg seen once can't
  be credibly forward-filled across hours.
- **Connection-outage overlay.** Join instants against
  `cold/ops/connection_events/**` (pair `disconnected`→`connected` per
  `shard_id`). If any leg's shard was in a known blind interval covering t, treat
  that leg's last quote as **stale-by-outage** (fail §4.3), even if `t − ts_i`
  looks fresh. Silence during an outage is loss, not a flat market.
- A basket failing coverage is **removed from the denominator**, tracked
  explicitly (`events_excluded_by_coverage`).

### 4.2 One-sided / missing quote
For A, a leg whose in-force quote has NULL `best_ask` is **incomplete → basket
ABSENT** (you cannot buy a leg with no ask). Symmetric on `best_bid` for B.

### 4.3 Staleness / freshness window (the #1 false-positive engine)
A leg silent for hours has a fossil quote; summing it with fresh legs says
nothing tradable. Leg i is FRESH at t iff `t − ts_i ≤ W_fresh`; else STALE →
basket ABSENT (not "expensive").
- **Primary `W_fresh = 60 s`** (matches the `bars.py` minute grain).
- **Mandatory sensitivity sweep `{5, 60, 300} s`.** If admissible-arb
  count/size explodes as `W_fresh` grows, the "arbs" are stale-quote illusions.
- Record `max_i (t − ts_i)` (least-fresh leg) per violation; report the edge
  distribution conditioned on this staleness bucket. Carry `max_leg_staleness_s`
  and `min_active_leg_fraction` (fraction of interval ticks with all legs ≤
  `W_fresh`) so reviewers can discount stale-leg-only intervals. **Staleness
  does not terminate an interval**: the edge persists at its last value until a
  tick changes it; it is reported, not hard-coded as an end.

### 4.4 Out-of-band / crossed / tick-grid
- Domain: every used price strictly `0 < p < 1` (DECIMAL(8,6) range
  0.000001–0.999999). Reject exact 0/1.
- Per-leg crossed `best_bid > best_ask` already filtered at read (§3). Do not
  confuse a per-leg crossed quote (corrupt) with the *basket sum* being < 1
  (the legitimate signal).
- Tick grid: each leg's `tick_size` (0.001 or 0.01, **verified two regimes**;
  can differ across legs of one event) sets the price grid. Flag; do not
  hard-reject; quotes off the grid as suspect; use the tick in the
  tick-fragility flag (§6.4).

### 4.5 Snapshot dependence (`is_snapshot`)
Initial-dump quotes arrive in a burst in the first ~2 s of a `connection_id`,
are the rows that get redelivered/duplicated, and on post-outage reconnect
reflect a catch-up book, not a tradable historical instant.
- **Default (headline): a leg whose in-force quote at t is an unconfirmed
  `is_snapshot = TRUE` row is NOT usable** until a steady-state (`is_snapshot =
  FALSE`) BBO arrives for it (or an identical steady-state quote confirms it
  within `W_fresh`). Carry `n_snapshot_legs` so any leak is auditable.
- **Sensitivity arm:** recompute including snapshots and report the delta. A
  robust arb is insensitive to it.

### 4.6 Resolution-window guard
Clean tradable window per event is `[max_i(first_quote_i), min_i(resolved_at_i)
− T_settle]`. Drop instants `t ≥ min_i(resolved_at_i)` (quotes pin to 0/1;
settlement noise) and the last `T_settle` before earliest resolution (UMA
proposal/dispute timing makes quotes non-economic). **`T_settle = 1 h`
primary, sweep `{0, 1, 6} h`.**

### 4.7 The conjunctive admissibility predicate
A `(event_id, t)` buy-violation is ADMISSIBLE iff **all** hold simultaneously:
eligible event (§2) ∧ in tradable window (§4.6) ∧ full coverage incl.
post_fix/density/no-outage (§4.1) ∧ all legs two-sided in the needed direction
(§4.2) ∧ all legs fresh (§4.3) ∧ all legs in-band (§4.4) ∧ no unconfirmed
snapshot dependence (§4.5) ∧ `1 − Σ_i ask_i(t) > 0`. The symmetric predicate
(ask→bid) defines admissible sell-violations, carrying the execution caveat.

---

## 5. Persistence: a violation is an INTERVAL, not an instant

A violation existing for one 1 ms tick is a crossed-feed artifact, not a
tradable arb (you cannot route N legs in 1 ms). Define a **violation episode**
as a maximal contiguous run of `basket_complete ∧ admissible ∧ edge > 0`. One
episode = one candidate trade (avoids counting a K-leg basket as K violations).
- Require `duration ≥ D_min` to count, swept `{0, 1, 5, 30} s`; headline `D_min
  ≥ 1 s` (one plausible round-trip). Edge is reported as a function of `D_min`.
- A momentary single-leg blip that closes the gap breaks persistence and ends
  the episode.

---

## 6. Exploitability cost model: does an admissible violation survive costs?

Applied per episode, over **local** silver parquet (zero further B2 cost).
Repo pessimism principles: cross the spread (already paid; buy uses asks),
cap fills by displayed depth, latency haircut on every action, capital lockup,
UMA-dispute tail; fees/gas ≈ 0.

### 6.1 Latency: the violation must OUTLIVE the time to act
Model the round trip from "the print that creates the violation is observable
on our socket" to "all K orders are acknowledged":
`L_total = L_feed + L_decide + L_send + (K−1)·L_perleg + L_match`.
- `L_feed`: measured proxy `received_at − ts`, per-event-day **p95** (clamp
  negatives to 0 per non-monotonic ts).
- `L_decide = 50 ms`; `L_send + L_match = 150 ms` (one order wire+engine).
- `L_perleg = 75 ms/leg` beyond the first; **K legs are K separate orders;
  the public CLOB has no native atomic NegRisk basket order.** A 5-leg basket
  carries `150 + 4·75 = 450 ms` of submission spread; an 11-leg basket (the 2nd
  commonest, §2) carries `150 + 10·75 = 900 ms`.
- **Three latency floors** reported: `{250, 500, 1500} ms` + serialization;
  **headline = 500 ms + serialization.**
- **The gate:** an episode survives latency iff `duration ≥ L_total`.
  **`edge_at_act = 1 − S_ask(t_start + L_total)`** (snapshot the basket after
  the book has had `L_total` to move against you). Report both `edge_at_touch`
  (at `t_start`) and `edge_at_act`; their gap is the mandatory **decay
  haircut**. `edge_at_act` (not touch) feeds depth/notional.
- **Legging risk:** because fills are sequential, report two variants;
  *all-or-nothing* (basket counts only if every leg's ask is still ≤ its
  `t_start` ask at `t_start + L_total`) and *partial-fill liability* (filled
  legs become unhedged inventory marked at next-print mid; carry `legging_loss`
  and the fraction `legged_out`).
- **Latency-truncation censoring:** episodes whose `t_start` is within
  `L_total` of `resolved_at` or of an outage window are **censored, not
  failures** (mirrors calibration's offset-cap exclusion); report the censored
  count.

### 6.2 Depth: cap notional by the thinnest leg
The whole edge can sit on a 1-share top-of-book. Parse `book.levels` with
`from_json(levels, '[{"p":"VARCHAR","s":"VARCHAR","side":"VARCHAR"}]')` then
`unnest` + cast; take the as-of `book` event at **`t_start + L_total`** (act
time). For buy we consume the ask side (resting `side='sell'` offers); for sell,
the bid side.
- **Touch (headline):** `q_touch = min_i size_at_best_ask_i`;
  `depth_capped_$_touch = edge_at_act × q_touch`. Min because a balanced basket
  buys the same q of every leg; the thinnest leg rations the trade.
- **Walk-the-book:** increase q in tick steps, accumulate per-leg VWAP; basket
  profitable at size q iff `Σ_i VWAP_ask_i(q) < 1`. Report `q_max` (largest
  profitable q, bounded by thinnest leg's total displayed depth),
  `depth_capped_$_walk`, and `eff_edge_walk = profit_walk / q_max`.
- **Depth admissibility:** a leg with no `book` event within 5 min of act time
  has **unknown depth → depth-incomplete**, excluded from depth-capped
  reporting (distinct from §4.1 coverage absence; flagged, may still appear in
  touch-edge-only reporting). **v1 may ship price-edge results before
  `negrisk_depth` is built**; depth is required only before any tradable-notional
  claim.

### 6.3 Capital lockup: first-order, not a footnote
**Verified clean-cohort lockup: median 6.3 d, p10 1.5 d, p90 27.6 d** (n =
234,746 legs). You pay `S_ask_filled` (actual VWAP cost of executed size) now,
receive $1 at `resolved_at`.
- `hold_days = (resolved_at − t_start)/1 day`; raw `r_raw = (1 − S_ask_filled)/
  S_ask_filled`; always report raw.
- `r_ann = (1 + r_raw)^(365/hold_days) − 1` **as a comparison aid only**, with
  an explicit small-`hold_days` explosion flag (a 0.4%/2-day/$30 edge
  annualizes to absurd, self-evidently uninvestable figures).
- **Hurdle** on annualized net edge: `r_ann ≥ hurdle`, `hurdle ∈ {0%, 10%,
  20%}` as columns; 20% is the "better than T-bills + risk premium" cut.

### 6.4 Tick fragility
Flag `edge_at_act < 0.5 × K × tick_size` as **tick-fragile**: a single adverse
requote on one leg can erase it.

### 6.5 UMA-dispute tail (deducted before the hurdle; sell-basket on-chain path)
The basket pays $1 only on clean resolution. **The cohort is by construction
clean-resolving (§2), so the dispute tail is a population-level survivorship
caveat, not a per-cohort-interval certainty.** Estimate `p_dispute` and
`E[loss | dispute]` from the *full* NegRisk resolution history (fraction whose
terminal `uma_resolution_status ∈ {disputed, requested}` or whose YES-leg sum ≠
1; the 154 voided + 6 anomalies), **per event, NegRisk only**. Apply
`edge_net = edge_at_act − p_dispute × E[loss|dispute]`; the hurdle is applied to
`edge_net`. Report `dispute_haircut` as its own column. *(Caveat: only 8
disputed/requested terminal events exist; `E[loss]` is unstable; report the
haircut as a sensitivity band, not a point.)*

**Sell-the-basket (B)** uses the on-chain CTF/NegRisk convert-or-mint path
(deposit $1 collateral to mint a full set), which carries gas, block-confirmation
latency (**seconds, not ms; §6.1's ms floors do not apply; use a separate
larger convert-latency floor**), and approval risk; proceeds are realized by
selling the minted set into the same thin books, so §6.2 depth-capping on the
**bid** side is typically binding. Reported in a separate table, never summed
into the headline.

### 6.6 Capacity / aggregate realism
The same capital can't be in two baskets at once. Report **non-overlapping
deployable notional**: greedily allocate a fixed bankroll across episodes
respecting `[t_start, resolved_at)` occupancy → total profit and
utilization-weighted annualized return. Report aggregate $ as both **naive-sum
upper bound** and **capacity-constrained**, plus concentration (fraction of
profit from the top 1% of events and from a single `neg_risk_market_id`: a
"strategy" that is one resolved election is not a strategy).

---

## 7. Detector: DuckDB gaps-and-islands (recommended over Python replay)

**Decision: stay in SQL.** Every instant's edge is a pure function of the
current BBO vector; there is no path-dependent state (inventory, queue
position) to justify a stateful Python replay; the heavy sort/forward-fill is
pushed into partitioned, asset-sorted parquet in C++. SQL also matches the
binding repo idiom (module-level `*_SQL` string + offline test + `COPY (...) TO
parquet`). Python replay only wins for path-dependent execution simulation,
which is *not* the measurement layer.

**Algorithm (per event, time-ordered):**
1. **Cohort & date scope.** From `negrisk_cohort` / `negrisk_legs`, derive the
   explicit `date=` partition set per event from `[first_start, last_resolved]`.
2. **`negrisk_bbo` silver.** Scan `events` where `event_type='best_bid_ask'`,
   semi-joined to `negrisk_legs.asset_id`, date-scoped, column-pruned
   (`ts, received_at, seq, connection_id, asset_id, best_bid, best_ask,
   is_snapshot, date`), `best_bid/ask NOT NULL`, `best_ask >= best_bid`. Apply
   the dedup QUALIFY (§3). Partition output by `date` for incremental re-runs.
3. **Forward-fill (ASOF).** Build the event's union tick axis `ticks =
   SELECT DISTINCT event_id, ts`. For each leg, `ASOF LEFT JOIN` the latest
   `best_ask/best_bid` with `q.ts ≤ t.ts` (fallback: `last_value(... IGNORE
   NULLS) OVER (PARTITION BY event_id, asset_id ORDER BY ts, received_at, seq)`).
   Carry `leg_last_ts` for staleness.
4. **Basket aggregate per (event_id, ts).** `n_legs_present = count(ask_ff)`,
   `sum_ask`, `sum_bid`, `max_leg_staleness_s = max(epoch(ts) −
   epoch(leg_last_ts))`, `any_leg_unquoted = bool_or(ask_ff IS NULL)`.
   `basket_complete = (n_legs_present = n_legs_expected) AND NOT any_leg_unquoted
   AND <all fresh within W_fresh> AND <no unconfirmed snapshot leg>`.
5. **Edge + flag.** `edge_buy = 1 − sum_ask`; `in_viol = (edge_buy > threshold)
   AND basket_complete`.
6. **Gaps-and-islands → intervals.** `island_id = SUM(CASE WHEN in_viol AND NOT
   lag(in_viol,1,FALSE) OVER (PARTITION BY event_id ORDER BY ts) THEN 1 ELSE 0
   END) OVER (PARTITION BY event_id ORDER BY ts)`, filtered to `in_viol`. Group
   by `(event_id, island_id)` → `start_ts, end_ts, duration_s, max_edge,
   mean_edge, twmean_edge (Σ edge·Δt / Σ Δt), n_ticks, max_leg_staleness_s,
   min_active_leg_fraction, n_snapshot_legs`. `HAVING duration_s ≥ D_min`.
7. **Sell side.** Re-run with `edge_sell = sum_bid − 1`, `UNION ALL`, tag
   `side='sell'` + `execution_caveat`.
8. **Cost pass (§6).** Join intervals to `negrisk_depth` and resolutions;
   compute `edge_at_act`, depth caps, lockup, dispute haircut, gate flags; all
   over local parquet.

This emits **one row per violation interval**, not one per tick.

---

## 8. Output schema: one row per violation interval

`studies/negrisk_violations.parquet`, partitioned by `date =
date_trunc('day', start_ts)`. See `output_schema` field for the typed column
list. Two tables: buy (headline) and sell (caveated). Aggregate deliverables:

1. **Survival ladder / funnel.** Violation counts at edge thresholds
   `{>0, ≥0.5%, ≥1%, ≥2%, ≥5%}`, recomputed at each successive gate (touch →
   latency-survived → depth-complete → hurdle-passed-net-of-dispute). The
   *shape of the collapse* is the finding. Report on `edge_at_act`, with
   `edge_at_touch` as the inflated baseline column. (0.5% ≈ the `K·tick`
   floor for a 5-leg 0.001-tick basket; below it the edge is inside the grid.)
2. **Exclusion funnel.** Counts removed at each gate: resolution-eligibility,
   coverage-era, leg-presence, density, outage overlay, staleness, one-sided,
   out-of-band, snapshot, depth-incomplete, latency-truncation; so the
   denominator is auditable and the headline is provably not one loose
   threshold.
3. **Threshold-sensitivity panel.** Count + median edge as functions of
   `W_fresh {5,60,300}s`, `D_min {0,1,5,30}s`, snapshot-in/out, `T_settle
   {0,1,6}h`, latency `{250,500,1500}ms`, hurdle `{0,10,20}%`. Robust = flat;
   fragile = monotone in the loosest setting.
4. **Duration distribution** per edge bucket (median, p90, fraction ≥
   500ms+serialization); the persistence finding.
5. **Staleness conditioning** (edge by `max_leg_staleness_s` bucket),
   **coverage-era split** (pre vs post), **leg-count split** (2-leg vs n≥3).
6. **Depth-capped $** distributions: naive-sum vs capacity-constrained, plus
   top-1%-event / top-`neg_risk_market_id` concentration.
7. **Return distribution** `r_raw`, `r_ann` by `hold_days` decile, small-
   `hold_days` explosion annotated.
8. **Negative controls** (§9 tests): time-shuffled per-leg series should yield
   ~0 admissible arbs.
9. **Headline format:** "On post_fix, after dedup/staleness/coverage gates,
   latency (500ms + 75ms/leg), thinnest-leg depth-capping, a 20%-annualized
   lockup hurdle, and an X% dispute haircut, N buy-basket episodes across M
   events were exploitable, totaling \$P capacity-constrained, of which Q% is
   one event." All numbers reproducible from the per-episode table.

---

## 9. Offline-testable surface (binding repo convention)

Every `*_SQL` string gets a no-network test over a synthetic in-memory `events`
view / `tmp_path` parquet, mirroring `test_minute_bars`/`test_calibration`. See
the `offline_tests` field for the full list.

---

## 10. B2 read-cost discipline & module layout

- **Never full-bucket LIST/scan** (memory: minutes-slow). Materialize the
  explicit `date=` partition set from cohort `[first_start, last_resolved]`.
- **Partition-prune `event_type` first** (`best_bid_ask` for BBO, `book` for
  depth); never scan `price_change`/`last_trade_price`/`raw`.
- **Column-prune hard**; never select `raw`; never select `levels` in the BBO
  pass.
- **Asset-prune via `(asset_id, ts)` zone maps** by semi-joining the small local
  `negrisk_legs` parquet.
- **Materialize silver once, sweep many times** over local parquet; the cost
  rationale for the silver/study split. Incremental by `date` partition. Reuse
  `pmr.catalog.connect()` (binds the B2 secret + the unioned `events` view).

**Module layout:** `src/pmr/silver/negrisk.py` (`NEGRISK_BBO_SQL`,
`NEGRISK_DEPTH_SQL`, builders) and `src/pmr/studies/negrisk.py`
(`NEGRISK_COHORT_SQL`, `NEGRISK_VIOLATIONS_SQL`, `NEGRISK_COVERAGE_SQL`, runners
+ argparse `main()` like `calibration.py`); tests in `tests/test_offline.py`.
**Build order (smallest correct path to a result):** cohort → `negrisk_bbo` →
buy violations with the `basket_complete` gate → coverage stratification → add
`negrisk_depth` + cost model → add sell side. The first three steps already
answer "do sum-to-one violations exist and persist among fully-covered
baskets"; everything after makes the P&L claim honest.

---

## 11. Conflicts resolved (record)

1. **Fractional-leg eligibility (hawk vs reality):** kept the all-binary check
   as cheap insurance but demoted it; verified 0 sum-1.0 events contain a
   fractional leg, so `winner_sum=1.0` is the discriminating filter. The 6
   "fractional" events *are* the 6 sum-anomalies.
2. **`uma_resolution_status='resolved'` cohort gate (hawk) → dropped as a
   filter** (removes 0 clean events) and converted to a carried column +
   survivorship caveat + dispute-tail stratum.
3. **Detector: SQL gaps-and-islands (architect) over Python replay**: chosen
   because measurement is stateless.
4. **Edge snapshot timing (realist):** headline uses `edge_at_act` (post-
   latency), with `edge_at_touch` as an inflated baseline; not the touch edge.
5. **Violation as interval, not instant** (all three agree); one episode = one
   candidate trade.
6. **Sell-basket** kept separate with an on-chain convert-latency floor; never
   in the headline (all three agree, realist's mechanism adopted).
7. **`W_fresh = 60s` / `D_min ≥ 1s` / `T_settle = 1h` headline** with full
   sweeps (hawk's thresholds, realist's ladders) reconciled into one
   sensitivity panel.

---

## Appendix A: detector algorithm (canonical)

Use a DuckDB gaps-and-islands SQL pipeline, NOT a Python event-replay engine. Justification: each instant's basket edge is a pure function of the current per-leg BBO vector; there is no path-dependent state (inventory, queue position, partial fills) in the *measurement* layer, so a stateful replay buys nothing and would re-implement the parquet sort/forward-fill on the client; SQL also matches the binding repo idiom (module-level *_SQL string + offline test + COPY TO parquet). Python replay is reserved only for the path-dependent execution simulation (sequential-fill legging), which is a cost-pass refinement, not the detector.

Steps:
1. COHORT & SCOPE (resolutions only, no B2): build negrisk_cohort + negrisk_legs; derive per event the explicit date= partition set from [first_start=min(start_date), last_resolved=max(resolved_at)]. negrisk_legs.asset_id is the allow-list for every B2 scan.
2. SILVER negrisk_bbo: scan events WHERE event_type='best_bid_ask', semi-join asset_id to negrisk_legs, date BETWEEN scoped bounds, column-pruned (ts, received_at, seq, connection_id, asset_id, best_bid, best_ask, is_snapshot, date), best_bid/ask NOT NULL, best_ask >= best_bid. Dedup via QUALIFY row_number() OVER (PARTITION BY asset_id, ts, best_bid, best_ask ORDER BY received_at, connection_id, seq)=1. Partition output by date.
3. FORWARD-FILL (ASOF): ticks = SELECT DISTINCT event_id, ts FROM bbo. For each leg ASOF LEFT JOIN latest best_ask/best_bid with q.ts <= t.ts (fallback last_value(... IGNORE NULLS) OVER (PARTITION BY event_id, asset_id ORDER BY ts, received_at, seq)). Ordering is ALWAYS ts, received_at, seq (never received_at alone) and the in-force quote is max(ts) with received_at,seq tiebreak; never let a later-arriving earlier-ts row overwrite a fresher ts (~10% non-monotonic). Carry leg_last_ts.
4. BASKET AGGREGATE per (event_id, ts): n_legs_present=count(ask_ff), sum_ask, sum_bid, max_leg_staleness_s=max(epoch(ts)-epoch(leg_last_ts)), any_leg_unquoted=bool_or(ask_ff IS NULL). basket_complete = (n_legs_present = n_legs_expected) AND NOT any_leg_unquoted AND all legs fresh (t-ts_i <= W_fresh) AND no unconfirmed is_snapshot leg.
5. EDGE + FLAG: edge_buy = 1 - sum_ask; in_viol = (edge_buy > threshold) AND basket_complete. (sell: edge_sell = sum_bid - 1.)
6. GAPS-AND-ISLANDS -> INTERVALS: island_id = SUM(CASE WHEN in_viol AND NOT lag(in_viol,1,FALSE) OVER (PARTITION BY event_id ORDER BY ts) THEN 1 ELSE 0 END) OVER (PARTITION BY event_id ORDER BY ts), restricted to in_viol rows. GROUP BY (event_id, island_id) -> start_ts=min(ts), end_ts=max(ts), duration_s, max_edge, mean_edge, twmean_edge=Σ(edge·Δt)/Σ(Δt) (primary magnitude), n_ticks, max_leg_staleness_s, min_active_leg_fraction, n_snapshot_legs, n_legs. HAVING duration_s >= D_min. An interval does NOT close on leg silence; the edge persists at its last value until a tick changes it; staleness is carried as a discount signal, not a terminator.
7. SELL SIDE: re-run with edge_sell > threshold, UNION ALL, side='sell', execution_caveat='needs_inventory_or_mint'.
8. COST PASS (local parquet, zero B2): join intervals to negrisk_depth + resolutions; compute edge_at_act = 1 - S_ask(t_start + L_total), depth caps (q_touch=min leg ask-side size, walk-the-book q_max where Σ VWAP_ask_i(q)<1), sequential-fill legging variants, lockup (hold_days, r_raw, r_ann), dispute haircut, and the gate-grid booleans.

Emits one row per violation INTERVAL (not per tick), avoiding K-fold overcount on K-leg baskets.

## Appendix B: output schema

- `event_id: VARCHAR; NegRisk event identity`
- `neg_risk_market_id: VARCHAR; for concentration analysis`
- `side: VARCHAR; 'buy' (under-priced, A) or 'sell' (over-priced, B, caveated)`
- `execution_caveat: VARCHAR; NULL for buy; 'needs_inventory_or_mint' for sell`
- `n_legs: INT; leg count of the event (cohort)`
- `leg_count_bucket: VARCHAR; '2' vs 'n>=3' stratum`
- `start_ts: TIMESTAMP; first tick of the violation interval (edge>threshold, basket_complete)`
- `end_ts: TIMESTAMP; last such tick`
- `duration_s: DOUBLE; epoch(end_ts)-epoch(start_ts)`
- `n_ticks: BIGINT; BBO ticks inside the interval`
- `threshold: DOUBLE; the edge cut parameter (provenance)`
- `max_edge: DOUBLE; peak gross edge in the interval`
- `mean_edge: DOUBLE; unweighted mean across ticks`
- `twmean_edge: DOUBLE; time-weighted mean edge (primary magnitude metric)`
- `edge_at_start: DOUBLE; edge on the opening tick (entry-realistic)`
- `edge_at_touch: DOUBLE; 1 - Σask at t_start (inflated baseline)`
- `edge_at_act_500: DOUBLE; 1 - Σask at t_start + L_total (headline 500ms+serialization); plus _250 and _1500 columns`
- `survives_latency_500: BOOLEAN; duration_s >= L_total (plus _250, _1500)`
- `legged_out: BOOLEAN; sequential-fill broke before all legs filled`
- `legging_loss: DOUBLE; realized loss on unhedged partial fills (partial-fill variant)`
- `q_touch: DOUBLE; min over legs of top-of-book ask-side size`
- `depth_capped_usd_touch: DOUBLE; edge_at_act * q_touch (headline notional)`
- `q_max: DOUBLE; max profitable basket size walking the ladder`
- `depth_capped_usd_walk: DOUBLE; integrated walk-the-book profit`
- `eff_edge_walk: DOUBLE; depth_capped_usd_walk / q_max`
- `depth_complete: BOOLEAN; every leg had an L2 book snapshot within 5min of act time`
- `tick_fragile: BOOLEAN; edge_at_act < 0.5*n_legs*tick_size`
- `S_ask_filled: DOUBLE; actual VWAP cost of executed size`
- `r_raw: DOUBLE; (1 - S_ask_filled)/S_ask_filled per dollar locked`
- `r_ann: DOUBLE; annualized comparison aid (flagged on small hold_days)`
- `hold_days: DOUBLE; (resolved_at - end_ts) in days`
- `lockup_days: DOUBLE; capital-lockup driver (resolved_at - start_ts)`
- `p_dispute: DOUBLE; per-event NegRisk dispute probability estimate`
- `dispute_haircut: DOUBLE; p_dispute * E[loss|dispute]`
- `edge_net: DOUBLE; edge_at_act - dispute_haircut (hurdle applied to this)`
- `passes_gate: BOOLEAN; grid over {hurdle x latency floor} full exploitability`
- `max_leg_staleness_s: DOUBLE; worst per-leg quote staleness in the interval`
- `min_active_leg_fraction: DOUBLE; fraction of ticks with all legs fresh (<= W_fresh)`
- `n_snapshot_legs: INT; legs whose quote came only from is_snapshot rows`
- `coverage_era: VARCHAR; 'pre_fix' (<=2026-06-10) or 'post_fix' (>=2026-06-11)`
- `censored: BOOLEAN; interval excluded by latency-truncation/outage/coverage`
- `censor_reason: VARCHAR; which exclusion applied`
- `winner_asset_id: VARCHAR; leg that resolved YES (realized-P&L join)`
- `resolved_at: TIMESTAMP; event resolution time`
- `uma_resolution_status: VARCHAR; carried for the dispute-tail stratum`

## Appendix C: offline tests required

- test_negrisk_cohort_sql: synthetic resolutions with (a) a clean 3-leg one-winner event, (b) a voided event (winner_sum 0), (c) a sum-2 anomaly, (d) an event with one payout_known=FALSE leg, (e) a 1-leg degenerate, (f) an event summing to 1.0 with one fractional 0.5 leg. Assert ONLY the clean event (a) survives, and that (f) is dropped by SUM(payout)=1.0 + all-binary (regression-pinning the verified fact that real data has zero such (f) cases but the filter still handles them).
- test_negrisk_violations_buy_interval: synthetic in-memory events, 3 legs of hand-placed best_bid_ask where Σask dips below 1 for a known span then recovers. Assert exactly one side='buy' interval with expected start_ts/end_ts/duration_s/max_edge/n_legs=3. Include an out-of-order ts row to prove ORDER BY ts (not received_at) forward-fill is robust.
- test_negrisk_incomplete_basket_excluded (MOST IMPORTANT: the data-hazard regression): 3-leg event where leg 3 has zero best_bid_ask rows that day; legs 1+2 alone sum < 1. Assert NO interval is emitted (basket_complete=FALSE), proving an incomplete basket can never manufacture a violation.
- test_negrisk_forward_fill_staleness: a leg quotes once then goes silent. Assert max_leg_staleness_s is computed correctly, the edge persists (interval does NOT close on silence), min_active_leg_fraction reflects the staleness, and the basket becomes ABSENT once t-ts_i exceeds W_fresh.
- test_negrisk_depth_levels_parse: synthetic book rows with hand-written levels JSON [{p,s,side}]. Assert best-ask size = size at the min sell price, best-bid size = size at the max buy price, q_touch = min over legs.
- test_negrisk_dedup_reconnect: duplicate best_bid_ask rows differing only in connection_id/received_at (redelivered snapshot). Assert the QUALIFY dedup collapses them to one tick and no phantom edge flicker appears.
- test_negrisk_sell_side: mirror of the buy interval test for Σbid > 1; assert side='sell', execution_caveat='needs_inventory_or_mint' present, and that sell rows are never summed into the buy headline aggregate.
- test_negrisk_snapshot_excluded: a leg whose only in-force quote at t is is_snapshot=TRUE makes the basket inadmissible until a steady-state quote confirms it; assert the headline path drops it and the snapshot-included sensitivity path keeps it (delta reported).

## Appendix D: open risks (must be disclosed in any writeup)

- book.levels JSON parsing to 'size at best bid/ask' is the highest-risk step: if the array's price/side encoding or sort order differs from the assumed [{p,s,side}] shape, q_touch/q_max and therefore notional/edge_net are wrong. The negrisk_depth path MUST be validated against real book rows before any tradable-notional claim; v1 price-edge existence/persistence results can ship without depth.
- BBO and book are separate streams; as-of joining a book L2 snapshot to a BBO instant can size depth off a stale ladder, and displayed Polymarket depth on thin legs may vanish on contact (reflexive/our-own liquidity), so q_max is an upper bound on executable size. The 5-min depth-staleness window is a judgment call.
- Latency assumptions (50ms decide, 150ms wire+match, 75ms/leg serialization) are unvalidated priors, not measured from a real order path; only L_feed is empirical (and corrupted by ~10% backwards-ts even after negative-clamp). Conclusions are sensitive to these; mitigated but not eliminated by the 3-floor sweep. If a native NegRisk basket/convert path exists with different mechanics, the sequential-legging model is pessimistic in the wrong way.
- Coverage stratification assumes a clean pre/post 2026-06-11 boundary, but an event whose lifetime straddles the fix can look complete on some ticks and incomplete on others; a systematically-thin leg that quotes rarely can pass basket_complete on sparse ticks while being effectively untradable. The N_min density floor and W_fresh are heuristics that bias the admissible set toward liquid events (survivorship toward where arbs are least likely).
- Survivorship toward clean resolution: the cohort uses resolution ground truth and is by construction the 33,677 clean-resolving NegRisk events, so violations are measured only on events that resolved cleanly; they may not generalize to the live trading population, and the dispute-tail haircut rests on only 8 disputed/requested terminal events, making E[loss|dispute] unstable in either direction.
- The outage overlay only catches losses logged in connection_events; SCHEMA warns upstream WebSocket drops can leave no seq gap and no connection event, so some silent-loss windows still pass the freshness gate and could manufacture stale-quote arbs. Even post_fix coverage is ~96%, so ~4% of legs silently never emit.
- net_edge / r_ann sign can flip with plausible free-parameter choices (200ms vs 500ms latency, the annualized opportunity-cost rate over lockup_days, the hurdle); the 'survives costs' conclusion MUST be reported as a function of these parameters via the sensitivity panel, never as a single number. Annualization on small hold_days is explosive and must be flagged, not headlined.
- Forward-fill correctness depends on the ~10% non-monotonic-ts handling being exactly right (max(ts) with received_at,seq tiebreak, never overwriting a fresher ts); a subtle off-by-one re-introduces the out-of-order LAG trap and phantom transient violations. ASOF JOIN memory/availability on the long-leg-count tail (up to 147 legs) was not load-tested.
- resolutions.parquet is a point-in-time snapshot (dated 2026-06-10); a leg silently re-resolved by UMA after the snapshot would not be reflected in payout/resolved_at, and capacity assumes capital releases exactly at resolved_at while UMA delays push real release later, making capacity-constrained returns optimistic.
