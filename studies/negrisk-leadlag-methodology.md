# Study "b": Cross-Market Lead-Lag in NegRisk Baskets: Authoritative Methodology Spec

**Repo:** the private research repo. **No code here**: an implementable written spec. Reuses study "a" infrastructure verbatim (`src/pmr/studies/negrisk.py`, `src/pmr/silver/negrisk.py`, `docs/studies/negrisk-methodology.md`, `tests/test_offline.py`). Discipline: **measurement before prediction**; pessimism in any tradability claim; resolutions are ground truth; everything offline-testable on synthetic events.

This merges three stance specs (estimator / tradability / confounds) into one. Conflicts are resolved inline and marked **[RESOLVED]**.

---

## 0. The question, and the estimand

For a NegRisk event with legs `{1..N}` (each YES token pays $1 iff it wins; exactly one wins, so YES mids sum ~1): **given a price innovation in lead leg A at exchange-time `t0`, is the subsequent (over horizon τ) price change of laggard B predictable in sign/size, beyond what the mechanical sum-to-one constraint forces contemporaneously?** Headline statistic = the **residualized lead-lag response** `R_{A→B}(τ)` and its **asymmetry** `Λ_{AB}(τ)=R_{A→B}(τ)−R_{B→A}(τ)`. This is a measurement, not a prediction; the cost-gated tradability pass (§7) runs only if the measurement survives §6/§9.

**Sign note.** Because YES mids sum ~1, the *mechanical* contemporaneous relation is **negative** (A up ⇒ siblings down). Genuine information-driven lead-lag is "B moves *beyond what the sum constraint forces*"; so everything is measured on **residualized** series (§2).

---

## 1. Empirical anchors (verified this session on the silver)

`data/silver/negrisk_bbo/2026-06-15_2026-06-17.parquet`: 6,530,991 rows, 506 events, 3,555 assets, 51,040 connections. Re-verify if the silver is rebuilt.

- **Inter-quote gap per leg:** p05 11ms, p25 41ms, **p50 116ms**, p75 1.13s, p90 40.4s, p95 127s, p99 1014s. Heavy idle tail ⇒ fixed-grid sampling is wrong; async-native is mandatory.
- **`received_at − ts`: median 12.1s GLOBAL and 11.8s PER-CONNECTION** (p95 of per-connection medians 21.96s; **0 negatives**). This is the archive's batched-write delay, **not** wire latency. **[RESOLVED; Proposal 2's "per-connection ~0.1s" is falsified.]** **Binding consequence: all lead-lag timing uses `ts` (exchange time) only; `received_at` is a dedup/ordering tiebreaker, never a clock, never to define τ, and not a usable `L_feed`.**
- **Spread is wide:** p50 0.05, p90 0.77, p99 0.93. ⇒ use **micro-price**, not mid; never trust a single-tick mid move below the spread.
- **Mid-move magnitude:** ~95% of consecutive ticks move the mid; median *nonzero* move 0.005, p99 0.25. The trigger threshold must clear bounce.
- **Quoting is concentrated:** the busiest leg carries **median 42% / p90 73%** of an event's quotes ⇒ the "leader = busiest leg" confound is empirically dominant (§5/§9).
- **Leg-count modes (cohort ∩ silver):** n=11 (244), n=3 (185), n=17 (26).

---

## 2. Price proxy and the sum-to-one residual (load-bearing)

**Proxy (primary) = size-weighted micro-price** `mp = (best_bid·ask_size + best_ask·bid_size)/(bid_size+ask_size)`. Sizes (`ask_top_size`, `bid_top_size`) come from the **already-built** `NEGRISK_DEPTH_SQL` (`book.levels` parser, with offline test `test_negrisk_depth_levels_parse`), as-of joined to each BBO tick on `ts`; carry `book_staleness_s` and fall back to plain mid (flagged, excluded from headline) when no book within 5 min. **Robustness arm = plain mid**, run end-to-end; a real signal must appear in **both**. **[RESOLVED:** micro-price is *not* blocked on building a new depth silver; the parser and test already exist; only the as-of join `negrisk_micro` is new.**]**

**Residualize the sum-to-one identity.** For leg B: `resid_B(t) = p_B(t) + Σ_{j≠B} p_j(t) − 1` over the OTHER legs' forward-filled proxies. Under perfect sum-to-one the mechanical part of B's move is differenced out; `resid_B` isolates B's *own* repricing. **All estimators run on `resid`, never raw `p`.** Also report the clean 2-series version: A vs its complement `1 − Σ_{j≠A} p_j`. If residualizing *destroys* the apparent lead-lag, the apparent signal **was** the constraint; that is a finding (§9.1). **Exclude n=2 events from the headline** (`resid_A ≈ −resid_B`; degenerate); send them to a diagnostic table.

---

## 3. Two time axes: keep them separate (the async pitfall)

- **Event-union axis (forward-fill estimators):** `SELECT DISTINCT event_id, ts`, ASOF `a.ts >= q.ts`, exactly as `NEGRISK_BASKET_SQL` builds it. Used for the residual panel and the event-response estimator.
- **Native event-time axis (HY estimator):** each leg's raw irregular quote times, consumed directly, **never resampled to a grid**.

Bind ordering ALWAYS to `(ts, received_at, seq)`, never `received_at` alone (~10% non-monotonic `ts`). Dedup via `QUALIFY row_number() OVER (PARTITION BY asset_id, ts, best_bid, best_ask ORDER BY received_at DESC, seq DESC)=1` (as-built keep-latest in `silver/negrisk.py`).

---

## 4. Estimators (the decisive choice)

| Estimator | Async-native? | Stale/idle legs | Bounce | Removes sum-to-one | Directional | Verdict |
|---|---|---|---|---|---|---|
| FF mid + lagged xcorr | No (grid) | Poorly | No | grid-biased | symmetric | **Baseline/foil only** |
| Hayashi–Yoshida lead-lag | **Yes** | Yes | partly | via residual returns | covariance | **Confirmatory** |
| Event-response on resid micro-price | **Yes** | Yes (gated) | **Yes** | **Yes** | **conditional response** | **PRIMARY** |

**[RESOLVED] PRIMARY = event-response on complement-residualized micro-price.** It is async-native (B sampled at its own last quote ≤ τ; no manufactured grid returns), conditions on a defined causal instant (A's observable move), and directly answers the predictive question. **CONFIRMATORY = Hayashi–Yoshida** lead-lag (`τ* = argmax|HY cross-corr|`) on residualized log-returns over native axes; it shares none of the forward-fill assumptions, so it cross-checks. **Require sign-agreement** between the event-response half-life and HY `τ*` (Proposal 3's discipline); disagreement ⇒ inconclusive, not averaged. **FF lagged cross-correlation is the documented-biased baseline; no conclusion may rest on it.**

**Event-response definition.** Trigger at `t0` when A printed a *new* quote with `|Δ resid_A| ≥ θ` (price units; grid `{0.01, 0.02(headline), 0.05, 0.10}`; 0.02 ≈ 4× the verified 0.005 median nonzero move) and the move is **sustained** (next A-quote within 250ms does not reverse >50%; sweep `s_min ∈ {0,250ms,1s}`). `σ=sign(Δ resid_A)`. Response: `R_{A→B}(τ)=E_events[σ·(resid_B(t0+τ)−resid_B(t0⁻))]`, with `resid_B(t0+τ)` = B's last quote `ts≤t0+τ`, `t0⁻` = B's last quote strictly before `t0`. **τ grid `{100ms,250ms,500ms,1s,2s,5s,10s,30s}`** (anchored to the 116ms median spacing; sub-100ms is noise, >30s risks independent news). Headline lag = **half-life** of `R(τ)`. Report R raw (dollars) and normalized by `|Δ resid_A|` (pass-through elasticity).

---

## 5. Choosing the lead leg + the busiest-leg trap

Two operationalizations, both reported: (1) **A-priori liquidity rank (pre-registered H1):** the most-liquid/most-quoted leg `A*` leads. (2) **Data-driven symmetric:** asymmetry `Λ_{AB}(τ)` and event-time lead fraction `φ_{A→B}` (share of co-moves where A strictly precedes B's first reaction), to let the data falsify H1.

**Busiest-leg control (the dominant confound; verified 42%/73% quote share).** Report asymmetry **within `quote_count_ratio = n_A/n_B` deciles**; use the symmetric "given both moved, who was first" statistic (fair coin under the null regardless of counts); pre-register `busiest_leg` as a named placebo (§9.2). Do not pool n=2 with n≥3.

---

## 6. Freshness, censoring, regimes, inference

- **Freshness-gate the complement** (reuse `basket_complete`): `resid_B` defined only if every constituent leg is fresh (`t−ts_leg ≤ W_fresh`) at both endpoints, else basket ABSENT; never imputed. `W_fresh` 60s primary, sweep `{5,60,300}s`. A signal that grows as `W_fresh` loosens is a forward-fill artifact.
- **Censoring (Proposal 3, load-bearing):** a lag is "B hasn't repriced yet" only while B is **live**. Right-censor B's reaction the instant B's feed goes silent (`W_live` sweep `{1,5,30}s`); use **survival analysis (Kaplan–Meier)** so a dead feed is never recorded as a long lag. Overlay `connection_events` outages; drop windows overlapping a known disconnect.
- **Regime split (mandatory):** in-play (burst) vs pre-match (quiet), by basket quote-intensity percentile + market metadata. Report **separately**; the credible shape is signal in-play, ~0 pre-match.
- **Inference:** pool with **events as the resampling unit**; **block bootstrap over events** (B≥1000) for all CIs; never i.i.d. tick-level SEs on 6.5M autocorrelated ticks. Block at the **episode** level. Partial-pooling random-effects so one hyperactive event can't drive the mean. BH-FDR across pairs; one pre-registered primary statistic per pair. **Effect-size gate:** `|asymmetry| ≥ 0.05` residualized-corr units AND median lead ≥ 1 tick.

---

## 7. Tradability test (Phase T): runs only behind the kill-switch

**[RESOLVED] KILL-SWITCH (binding):** Phase T runs only for pairs where the measurement is corroborated (§9) **and** `τ_star ≥ L_total^min`. A lead-lag shorter than your reaction time is unexploitable; measure, report, do not backtest.

**The trade (single-leg directional micro-momentum):** when A moves at `t0` and B has not yet repriced (B's in-force quote `ts < t0`), B's resting quote is about-to-be-stale. Predicted B direction `= sign(Δ resid_A)·sign(β_AB)`. **Entry = cross B's spread** (buy at `best_ask_B` / sell at `best_bid_B`); always pay B's half-spread.

**Latency (reuse `latency_budget`, n_legs=1, no per-leg term):** `L_total = L_feed + L_DECIDE_S(0.050) + L_WIRE_S(0.150)`. **`L_feed` cannot come from `received_at`** (§1); use **assumed floors `{250ms, 500ms(headline), 1500ms}`**, `L_total^min` = 250ms. **Fill price = B's quote ASOF at `fill_ts = t0 + L_total`, never at `t0`** (the book has had `L_total` to move against you).

**Fill + depth cap:** walk B's book at `fill_ts` (existing `negrisk_depth` ladder); entry `= VWAP_B(q)`; cap by B's single-leg displayed depth `q_max_B`; depth-incomplete ⇒ excluded from notional reporting. `q_max_B` is an upper bound (reflexive liquidity).

**Signal threshold:** require `|β_AB·Δ resid_A| > (ask_B − bid_B) + 2·tick_B` at the trigger (predicted catch-up clears the spread you pay). Sweep; robust = flat.

**Exit (two policies, two spread crossings in the headline):** (1) convergence to `γ=0.7` of `B_mid(t0)+β·Δ` (sweep `{0.5,0.7,1.0}`), exit ASOF at `exit_ts+L_total`; (2) fixed-horizon at `t0 + H·τ_star` (`H` headline 2, sweep `{1,2,4}`). The horizon exit **surfaces adverse selection**: trades where B never converged close at a loss that MUST appear in PnL.

**PnL:** `direction·(B_exit_fill − B_entry_fill) − costs`, fees/gas ≈ 0, no favorable rounding. Lockup is seconds-to-minutes (a flip, not a hold-to-$1 basket), so the multi-day `r_ann` hurdle does not dominate; report `r_raw` plus inventory-time-weighted annualization with a small-horizon explosion flag. Triggers within `L_total` of `resolved_at`/outage are **censored**, not failures. **Phase T is a stateful Python event-replay** (path-dependent), the case the methodology reserves Python for; Phase M stays SQL/ASOF.

**Verdict TRADABLE** only if, net of both spread crossings, post-latency, depth-capped, surviving all controls: mean net PnL/trade with a bootstrap CI **excluding 0**; hit rate **vs the spread-implied break-even**; Sharpe/t-stat; **non-overlapping** capacity (greedy occupancy) with top-1%-trigger and single-market concentration; a **latency-decay curve** (if profitability needs <250ms ⇒ not exploitable by a non-colocated taker).

---

## 8. Implementation skeleton (mirror study "a")

`src/pmr/silver/negrisk.py` gains `NEGRISK_MICRO_SQL` (as-of join BBO ↔ existing depth → `microprice, bid_size, ask_size, book_staleness_s`). New `src/pmr/studies/negrisk_leadlag.py`: `NEGRISK_RESID_SQL`, `NEGRISK_TRIGGERS_SQL`, `NEGRISK_RESPONSE_SQL`, `NEGRISK_LEADLAG_EVENTTIME_SQL` (event-time first-reaction), Python `hayashi_yoshida()`, `survival_reaction_times()`, `block_bootstrap_asymmetry()`, `replay_leadlag()` (Phase T), runners + argparse `main()`. New doc `docs/studies/negrisk-leadlag-methodology.md`. Tests in `tests/test_offline.py` alongside `test_negrisk_*`.

**Build order (cheapest path to a falsification verdict):** (1) `negrisk_micro` + residual panel + freshness/live gates; (2) event-time first-reaction + survival censoring; (3) **negative controls FIRST** (NC1/NC2 must read ~0 before any real number is believed); (4) HY cross-check; (5) regime split + FDR/bootstrap inference; (6) latency/tradability gate. Steps 1–3 already answer "is there *any* real, non-placebo, non-mechanical lead-lag."

---

## 9–12

Negative controls, falsification rule, output schema, offline tests, and open risks are enumerated in the corresponding structured fields. Scope: **post_fix (≥2026-06-11) only**, headline **n≥3**, micro **and** mid arms, in-play regime.

---

## Appendix A: estimator (canonical)

PRIMARY (headline): event-response / impulse estimator on COMPLEMENT-RESIDUALIZED MICRO-PRICE, on exchange time ts. CONFIRMATORY: Hayashi-Yoshida (HY) lead-lag cross-correlation on residualized log-returns, async-native (no forward-fill). DEMOTED BASELINE/FOIL only: forward-filled lagged mid cross-correlation (biased; no conclusion may rest on it).

Exact definitions:
- Price proxy (primary): size-weighted micro-price mp = (best_bid*ask_size + best_ask*bid_size)/(bid_size+ask_size), where ask_size/bid_size are top-of-book sizes from the existing NEGRISK_DEPTH_SQL silver (ask_top_size, bid_top_size), as-of joined to each best_bid_ask tick on ts; carry book_staleness_s and fall back to plain mid (bid+ask)/2 (flagged microprice_unavailable, excluded from headline) when no book within 5min. Robustness arm: plain mid run end-to-end; a real signal must appear in BOTH arms.
- Residualization (load-bearing, neutralizes the sum-to-one identity): for leg B, resid_B(t) = p_B(t) + sum_{j != B} p_j(t) - 1 over the OTHER legs' forward-filled proxies on the event-union axis. All estimators run on resid, never raw p. Also report the clean 2-series version: leg A vs its synthetic complement (1 - sum_{j != A} p_j).
- Returns: for HY use log-return of resid; for the event-response estimator use ARITHMETIC change of resid (the dollar catch-up is the economic quantity). Guard p in [1e-4, 1-1e-4].
- Lag tau (event-response): R_{A->B}(tau) = E_over_events[ sigma * (resid_B(t0+tau) - resid_B(t0^-)) ], sigma = sign(delta resid_A) at a trigger t0 where |delta resid_A| >= theta and the move is sustained (next A-quote within 250ms does not reverse >50%). resid_B(t0+tau) is B's last quote with ts <= t0+tau (forward-fill of the RESIDUAL on the event axis); t0^- is B's last quote strictly before t0. tau grid {100ms,250ms,500ms,1s,2s,5s,10s,30s}; theta grid in PRICE units {0.01,0.02(headline),0.05,0.10}. Headline lag = half-life of R(tau) (tau reaching 50% of the 30s asymptote).
- Lag tau (HY): shift B's intervals by delta over the tau grid; tau* = argmax |HY cross-corr|, on native per-leg quote times, NO resampling.

Justification (decisive, grounded in verified data on data/silver/negrisk_bbo/2026-06-15_2026-06-17.parquet, 6.53M rows, 506 events): (1) ts-only timing because received_at-ts is median 12.1s globally AND median 11.8s PER-CONNECTION (p95 of per-connection medians 21.96s, 0 negatives) -- a batch-write delay, NOT wire latency, so received_at cannot clock a seconds-scale lead-lag and is only a dedup/ordering tiebreaker. (2) Micro-price because spread p50=0.05/p90=0.77 makes mid bounce by half-a-spread on a one-sided requote; the depth silver and its parser already exist (NEGRISK_DEPTH_SQL, test_negrisk_depth_levels_parse), so micro-price is unblocked at the silver layer. (3) Event-response is the headline because it is async-native (B sampled at its own last quote, no manufactured grid returns), conditions on a clearly-defined causal instant (A's observable move), and directly answers the directional/predictive question -- with residualization removing the contemporaneous identity so what remains is genuine lag. (4) HY confirms without sharing the forward-fill assumption; require sign-agreement between the two or the result is inconclusive. (5) theta in price units (headline 0.02 ~ 4x the verified median nonzero mid move 0.005) plus a 250ms sustain filter because ~95% of consecutive ticks move the mid by tiny bounce amounts. (6) tau grid anchored to the verified 116ms median inter-quote spacing (sub-100ms is below median spacing/noise; >30s risks independent-news contamination). Two-leg events are EXCLUDED from the headline (with n=2 the two YES legs are mechanical complements, resid_A = -resid_B, so any "lead-lag" is the single binary's own bid/ask dynamics).

## Appendix B: measurement steps

1. Step 0 - Reuse cohort verbatim. Eligible events from data/studies/negrisk_cohort.parquet (winner_sum=1.0, all-binary, n_legs>=2); leg allow-list from negrisk_legs.parquet. Restrict to post_fix (>=2026-06-11; silver covers 2026-06-15..06-17) and to FULLY-QUOTED events (every expected leg present with >=10 best_bid_ask rows on the window). HEADLINE = n_legs>=3 only; n=2 events go to a separate diagnostic table, never the headline. Verified leg-count modes in this silver: n=11 (244 events), n=3 (185), n=17 (26).
2. Step 1 - Build the negrisk_micro silver (one-time, local). As-of join each best_bid_ask tick (canonical per-leg quote) to the most recent book snapshot per asset from the EXISTING NEGRISK_DEPTH_SQL output (ask_top_size as ask_size, bid_top_size as bid_size); add microprice, book_staleness_s. Reuse the canonical-quote machinery verbatim: event_type='best_bid_ask' only; dedup QUALIFY row_number() OVER (PARTITION BY asset_id, ts, best_bid, best_ask ORDER BY received_at DESC, seq DESC)=1 (the as-built keep-latest behavior in src/pmr/silver/negrisk.py); ordering ALWAYS (ts, received_at, seq) NEVER received_at alone (~10% non-monotonic ts); read-time filter best_bid/ask NOT NULL, best_ask>=best_bid, 0<p<1; carry is_snapshot.
3. Step 2 - Build the residual panel (SQL, mirrors NEGRISK_BASKET_SQL). Event-union axis (SELECT DISTINCT event_id, ts); ASOF LEFT JOIN each leg's in-force micro-price (a.ts >= q.ts); compute C_B = sum of OTHER legs' forward-filled proxies and resid_B = p_B + C_B - 1 per (event, ts, leg). Carry leg_last_ts and max_leg_staleness_s. Freshness-gate the complement: resid_B is DEFINED only if every constituent leg is fresh (t - ts_leg <= W_fresh) at both endpoints, else the basket is ABSENT (reuse the basket_complete logic) -- never imputed. W_fresh primary 60s, sweep {5,60,300}s. Run a per-leg bounce ACF diagnostic: if lag-1 autocorr of mid returns < -0.2 but micro-price ~0, that is the bounce signature; headline uses whichever series has |acf1|<0.1.
4. Step 3 - Choose the lead leg two ways. (a) A-priori liquidity rank (pre-registered H1): within each event rank legs by leg_volume (negrisk_legs) and by silver quote-count; designate the most-liquid/most-quoted leg A*. Verified: the busiest leg carries median 42% / p90 73% of an event's quotes. (b) Data-driven symmetric: for every ordered pair (A,B) compute the lead-lag asymmetry Lambda_{AB}(tau) = R_{A->B}(tau) - R_{B->A}(tau) and the event-time lead fraction phi_{A->B} (share of co-moves where A strictly precedes B's first reaction), letting the data falsify H1. Report results stratified WITHIN quote_count_ratio = n_A/n_B deciles so a leader that only leads in the high-ratio decile is exposed as a quoting-intensity artifact, not information flow.
5. Step 4 - Detect triggers (SQL). Per leg flag ticks where |delta resid| > theta AND the 250ms sustain filter passes; the trigger fires only on a tick where A printed a NEW quote (never on a forward-filled carry). Emit (event_id, lead_asset, t0, sigma, trigger_size). The L-move clock starts only from a fresh, two-sided, in-band, non-snapshot A quote.
6. Step 5 - Measure the response (SQL/pandas, event-response estimator). For each trigger x laggard B x tau: ASOF-join resid_B at t0+tau and t0^- on ts only; emit R rows raw and normalized by |delta resid_A| (pass-through elasticity). RIGHT-CENSOR B's reaction interval the instant B's feed goes silent (B not live within W_live of t; W_live sweep {1,5,30}s); use survival analysis (Kaplan-Meier) on first-reaction times so a dead feed is never recorded as a long lag. Overlay connection_events outages: drop any A-move or B-reaction window overlapping a known disconnect.
7. Step 6 - HY confirmatory estimator (pandas, native axes). Interval-overlap covariance over the delta grid per pair on residualized log-returns, no resampling. tau* = argmax |HY cross-corr|. The event-response half-life and HY tau* must agree in SIGN and order of magnitude; disagreement is reported as a red flag / inconclusive, not averaged.
8. Step 7 - Regime split (mandatory). Tag each event-day window in-play (burst) vs pre-match (quiet) by basket quote-intensity percentile and market metadata (slug/question identify sports/live markets). Report lead-lag SEPARATELY per regime; the credible shape is signal in-play, ~0 pre-match. Verified 5.1%-class burstiness makes regimes separable. A uniform-across-regimes signal is suspicious (more likely mechanical than information flow).
9. Step 8 - Aggregate with correct inference. Pool across events of the same structural class (stratified by n_legs bucket and liquidity-rank-gap) with EVENTS as the resampling unit. Block bootstrap over events (resample whole events, B>=1000) for all CIs -- never i.i.d. tick-level SEs on 6.5M autocorrelated ticks. Cluster blocking at the EPISODE level (a fast in-play run fires many correlated triggers). Report a partial-pooling random-effects estimate so one hyperactive event/market cannot drive the pooled mean. BH-FDR across pairs for per-pair claims; pre-register ONE primary statistic per pair (asymmetry at E2's median reaction lag), not a per-lag scan. Effect-size gate: require |asymmetry| >= 0.05 residualized-corr units AND median reaction lead >= 1 tick to count as a finding (with millions of ticks, trivial effects are 'significant').
10. Step 9 - Emit outputs (see output_schema) and only then proceed to the tradability test, gated by the kill-switch in tradability_test.

## Appendix C: tradability test

PHASE T runs ONLY for pairs that pass measurement (Phase M) AND clear a binding KILL-SWITCH: post-control residualized lead-lag is significant (event-response >=2 SE in the seconds band, HY tau* sign-agrees, all negative controls pass, present in both micro and mid arms) AND tau_star >= L_total^min, the fastest achievable reaction time. A lead-lag shorter than your reaction time is unexploitable by construction -- measure it, report it, do NOT backtest it.

The trade (directional micro-momentum on the laggard): when lead leg A makes a sustained move at t0 and laggard B has not yet repriced (B's in-force quote ts < t0), B's resting quote is about-to-be-stale; predicted B direction = sign(delta resid_A) * sign(beta_AB). ENTRY = cross B's spread aggressively in the predicted direction (buy B at best_ask if predicted up, sell at best_bid if down) -- you always pay B's half-spread. This is a SINGLE-LEG trade (one CLOB order), not a basket.

Latency model (reuse latency_budget from src/pmr/studies/negrisk.py with n_legs=1, so NO per-leg serialization term): L_total = L_feed + L_DECIDE_S(0.050) + L_WIRE_S(0.150). CRITICAL: received_at-ts in this archive is a 12.1s batch-write delay (verified median 12.1s global, 11.8s per-connection), so it CANNOT be used as L_feed. Use ASSUMED floors {250ms, 500ms(headline), 1500ms} and report the whole sweep -- the L_total^min for the kill-switch is the 250ms floor (= 0.050+0.150+0.050 rounded to floor). Fill price = B's quote ASOF at fill_ts = t0 + L_total, NEVER at t0 (the book has had L_total to move against you). If B converges before fill_ts, the edge is gone and the trade closes flat-or-worse -- this is the core pessimism.

Fill + depth cap: walk B's book at fill_ts using the existing negrisk_depth ladder; entry S_fill = VWAP_B(q) consuming resting size in the trade direction; cap notional by B's single-leg displayed depth (q_max_B = largest size still profitable after predicted convergence). Depth-incomplete (no book within 5min of fill_ts) -> excluded from notional reporting, may appear in price-edge-only reporting. Reflexive-liquidity caveat: displayed depth may vanish on contact, so q_max_B is an upper bound.

Signal threshold: only trigger when predicted catch-up clears the spread you pay: require |beta_AB * delta resid_A| > (ask_B - bid_B) + 2*tick_B at the trigger. Sweep the multiplier; robust = flat.

Exit (two policies, reported side by side, BOTH crossing the spread a second time = two spread crossings in the headline): (1) Convergence exit -- target B_mid(t0) + beta_AB*delta_A, exit when B reaches gamma=0.7 of the way (sweep {0.5,0.7,1.0}), exit price ASOF at exit_ts + L_total. (2) Fixed-horizon exit -- force-close at t0 + H*tau_star (H headline 2, sweep {1,2,4}) at the prevailing crossed quote. The horizon exit is what surfaces ADVERSE SELECTION: trades where B never converged (A's move reverted) close at a loss that MUST appear in realized PnL -- never assume convergence.

Realized PnL per trade: pnl = direction * (B_exit_fill - B_entry_fill) - costs; fees~0, gas~0 (off-chain CLOB). No favorable rounding. Capital lockup is seconds-to-minutes (a flip, not a hold-to-$1 basket), so the multi-day r_ann hurdle does NOT dominate; report r_raw per trade plus an inventory-time-weighted annualization with a small-horizon explosion flag. Triggers within L_total of resolved_at or an outage are CENSORED, not failures.

Verdict (TRADABLE only if, net of both spread crossings, post-latency, depth-VWAP-capped, surviving all negative controls): mean net PnL/trade with a bootstrap CI EXCLUDING 0; hit rate reported AGAINST the spread-implied break-even hit rate (55% is worthless if break-even is 60%); Sharpe/t-stat; non-overlapping capacity (a leg cannot be in two trades at once -- greedy occupancy allocation) with top-1%-of-triggers and single-neg_risk_market_id concentration; and a latency-decay curve (mean PnL vs latency floor). If profitability needs <250ms it is declared NOT exploitable by a non-colocated taker. Phase T is a stateful Python event-replay (path-dependent: entry price, inventory, exit condition), not the SQL detector -- this is exactly the path-dependent execution simulation the negrisk methodology reserves Python replay for.

## Appendix D: negative controls

- NC1 Time-shuffle (temporal placebo, MUST read ~0): independently circular-block-shuffle each leg's residual series in time within the event window (preserves each leg's marginal autocorr/bounce/spread, destroys cross-leg temporal alignment); recompute R_{A->B}(tau) and phi. Must collapse to ~0 at all tau != 0. If shuffled F still 'follows' A, the estimator is detecting contemporaneous structure (bounce or sum-constraint leakage), not lead-lag -- estimator is broken, all positive results void.
- NC2 Cross-event placebo (economic placebo, MUST read ~0): pair leg A of event E with leg B' of an UNRELATED event E' (different neg_risk_market_id, different topic), ideally overlapping in wall-clock time so the burst-intensity confound is present. R must be ~0. If cross-event pairs show lead-lag, the result is a market-wide common factor / shared activity clock, not pairwise information flow.
- NC3 Reverse-time: run the estimator on time-reversed residual series. A genuine causal lead-lag is asymmetric under reversal; bounce/mechanical effects are roughly symmetric. Report R_forward(tau) - R_reversed(tau).
- NC4 Bounce / 2-quote confirmation: recompute with mid (not micro-price) AND with a trigger that requires >=2 consecutive same-direction A-quotes (and a same-direction move of BOTH best_bid AND best_ask, rejecting single-sided flicker). If R survives micro-price but dies under 2-quote confirmation, it was bounce.
- NC5 Contemporaneous-residual sanity: R_{A->B}(0+) (first B-quote after t0) must be SMALL after residualization (the identity was removed). A large tau->0 residual response means residualization failed (e.g. a leg missing from the complement) -- debug before trusting any tau>0 number.
- NC6 Busiest-leg placebo (the empirically dominant confound -- verified busiest leg holds median 42%/p90 73% of quotes): pre-register tag busiest_leg per event. If the set of measured 'leaders' is JUST the busiest_leg set (rank correlation of lead-strength with quote-share > 0.8) and the asymmetry vanishes within quote_count_ratio deciles, the result is confounded by quoting intensity and FAILS.
- NC7 Sum-constraint residual (tradability arm): re-run the PnL backtest on B's return orthogonalized to the contemporaneous basket move; the edge must survive residualization or it is the mechanical constraint, not a predictable lag.
- NC8 Random-direction (tradability arm): replace sign(beta_AB) with a coin flip; PnL must be ~0 minus spread, proving direction carries the edge.
- Reporting rule: NC1 and NC2 are mandatory and run on the IDENTICAL pipeline (same residualization, gates, multiple-testing correction), plotted side-by-side with the real result so the real-vs-placebo gap is visible at a glance. If either fires, the estimator is void.

## Appendix E: falsification rule

- ["The lead-lag hypothesis is FALSIFIED (pre-registered, on post_fix n_legs>=3 in-play data after all controls) if ANY of:", "1. Residualization kills it: asymmetry on RAW returns is positive but collapses to within the block-bootstrap CI of zero on RESIDUALIZED returns at every tau -> the apparent signal was the sum-to-one constraint, not lead-lag.", "2. It is just the busiest leg: lead-strength rank-correlates with quote-share > 0.8 AND the asymmetry vanishes within quote_count_ratio deciles -> artifact of quoting intensity.", "3. Negative controls fire: NC1 (time-shuffle) or NC2 (cross-event) produce |asymmetry| or |phi-0.5| statistically indistinguishable from the real pairs -> the pipeline cannot tell signal from placebo; every positive result is void.", "4. It is staleness: the lead-lag magnitude grows monotonically as W_live/W_fresh loosen and disappears at the tight setting -> 'lag' = dead feed.", "5. It fails multiple testing: zero pairs survive BH-FDR at the pre-registered q, OR the pooled random-effects asymmetry CI includes zero, OR it fails the effect-size gate (|asymmetry|<0.05 or median lead <1 tick).", "6. The two estimators disagree in SIGN of the lead direction for the pooled estimate (event-response half-life vs HY tau*) -> inconclusive, treated as falsified for the directional claim.", "CORROBORATED (measurement only, NOT yet tradable) iff: residualized R(tau*) is positive beyond the effect-size gate, sign-consistent across event-response and HY and across wall-clock/event-time clocks, survives FDR, is concentrated in-play, robust across freshness/theta/regime sweeps, present in BOTH micro and mid arms, and BOTH NC1 and NC2 read ~0.", "Separately TRADABLE only if (a higher bar this study may fail even when corroborated): the kill-switch passes (tau_star >= L_total^min) AND, at the 500ms latency floor, the depth-capped net-of-two-spread-crossings realized PnL has a bootstrap CI excluding 0 with hit rate above the spread-implied break-even. A real but sub-latency (e.g. <250ms) lead-lag is reported as a valid measurement about price discovery and an explicit NON-finding about profit -- consistent with the repo's two prior null results and its measurement-before-prediction discipline."]

## Appendix F: output schema

- `data/studies/negrisk_leadlag.parquet (one row per measurement cell): event_id, neg_risk_market_id, lead_asset(A), lag_asset(B), n_legs, leg_count_bucket, tau, proxy{micro,mid}, theta, w_fresh, w_live, regime{inplay,prematch}, control{none,shuffle,cross_event,reverse,bounce2q}, R, R_norm, n_triggers, se, half_life_s, max_leg_staleness_s, book_staleness_s, quote_count_ratio`
- `data/studies/negrisk_leadlag_summary.parquet (per n_legs bucket x liquidity-gap bucket x regime): half_life_s, peak_R, hy_tau_star, sign_agreement{E1,E2}, phi_lead_fraction, asymmetry_at_primary_tau, fdr_q, n_pairs_surviving_fdr, n_pairs_surviving_bonferroni, control_pass_flags(NC1..NC6), effect_size_gate_pass, busiest_leg_rank_corr, top_event_pnl_share, top_market_pnl_share`
- `data/studies/negrisk_leadlag_eventtime.parquet (survival/first-reaction): event_id, lead_asset, lag_asset, t0, reaction_time_s, censored, censor_reason, regime, n_intervening_quotes (event-clock)`
- `data/studies/leadlag_trades.parquet (Phase T, one row per simulated trade): event_id, neg_risk_market_id, lead_asset(A), lag_asset(B), n_legs, trigger_ts(t0), tau_star, beta_AB, dA, theta_A, l_total_s, fill_ts, entry_side, entry_fill_vwap, q_touch_B, q_max_B, depth_complete, exit_policy, exit_ts, exit_fill_vwap, holding_s, converged, adverse_reversed, pnl_per_share, pnl_usd, censored, censor_reason, coverage_era, control_arm`
- `Verdict string (reproducible from leadlag_trades.parquet): 'On post_fix, after both spread crossings, a 500ms latency fill, B-side depth-VWAP capping, and surviving time-shuffle / cross-event / sum-residual / busiest-leg controls, the A->B lead-lag yielded mean net PnL X c/share (95% CI [.,.]), hit rate H% vs break-even B%, Sharpe S, capacity $C non-overlapping, of which Q% is one market -- TRADABLE / NOT TRADABLE.'`

## Appendix G: offline tests

- test_resid_removes_sum_identity: 3 legs constructed to sum exactly to 1 with a pure mechanical anti-move (A up, others down by identity, no temporal lead) -> raw asymmetry non-zero but all resid ~0 and R(tau) ~0 at every tau (proves the sum-to-one identity is neutralized; regression-pins the confound-2 control).
- test_event_response_recovers_known_lag: synthetic A jumps at t0, B copies the move after a hard-coded 800ms lag -> R_{A->B}(tau) ~0 for tau<800ms, rises to the planted size by tau>=800ms, half-life ~800ms, reverse-direction R_{B->A} ~0 and phi_{A->B} ~1.
- test_async_no_grid_artifact: A and B quote on coprime irregular schedules -> the event-response estimate is invariant to a 2x densification of A's quote times (no grid dependence), while the forward-filled fixed-grid baseline visibly shifts (documents the bias the headline avoids).
- test_freshness_gate_drops_stale_complement: one complement leg goes silent past W_fresh -> resid undefined, trigger/response rows dropped (basket-ABSENT), not imputed.
- test_stale_is_censored: laggard B goes silent after A moves -> reaction time recorded CENSORED (not a long lag) and excluded from the raw-lag mean (confound-3 / survival control).
- test_busiest_leg_placebo: give A 10x B's quote count with NO real lead -> the quote-count-balanced / event-time symmetric estimator returns phi ~0.5 (confound-4 control), documenting that a naive count-based estimator would falsely call A the leader.
- test_negative_control_shuffle (NC1) and test_negative_control_cross_event (NC2): on a planted-lag dataset, time-shuffle and cross-event placebo collapse R to ~0.
- test_bounce_not_lead_lag: A and B each bounce on their own spread with NO cross-dependence -> micro-price + 2-quote-confirmation response ~0 even though raw-mid lagged xcorr is non-zero (documents bounce inflation and that the recommended path rejects it).
- test_two_leg_excluded: assert n_legs=2 events never enter the headline lead-lag table.
- test_ts_ordering_out_of_order: include ~10% backwards-ts rows -> forward-fill takes max(ts)<=tau with (received_at,seq) tiebreak and the response is unchanged (reuses the non-monotonic-ts guard).
- test_leadlag_latency_fill: assert the Phase-T fill price is B's quote at t0+L_total, not at t0; a B that repriced inside L_total yields the worse fill.
- test_leadlag_horizon_exit_adverse_reversal: A reverses; the fixed-horizon exit closes at a loss that appears in realized PnL (no silent drop), and both spread crossings are charged.
- test_leadlag_depth_vwap: B book walk gives the correct VWAP and q_max_B (reuses the existing test_negrisk_depth_levels_parse fixture shape).

## Appendix H: open risks

- received_at is a ~12s batched-write delay (verified median 12.1s global AND 11.8s per-connection, 0 negatives) -- so this archive CANNOT reconstruct the true real-time observability lag of A's move on a live socket. Even a cleanly-measured exchange-time lead-lag does NOT establish it was ACTIONABLE; the tradability latency floors {250,500,1500}ms are ASSUMED priors, and the whole verdict is sensitive to them (mitigated by the sweep, not eliminated). Note this directly falsifies Proposal 2's premise that per-connection latency is ~0.1s.
- Only 3 post_fix days (2026-06-15..06-17, ~363 fully-quoted events, modes n=11/n=3) are available; lead-lag in seconds needs many independent fast in-play episodes for power. With BH-FDR across thousands of (event x pair) tests, the event-block bootstrap + random-effects pooling may show wide CIs -- the honest outcome may be 'cannot reject no-lead-lag at this sample size'. Any positive finding must be flagged as needing replication on more post_fix days.
- Micro-price needs top-of-book SIZES from the separate book L2 stream as-of joined to BBO; the book.levels JSON parse is the highest-risk inherited step (a stale/mis-sorted ladder gives a wrong micro-price). The negrisk_depth builder and its parser already exist and have an offline test, but negrisk_micro (the as-of join into BBO) must still be validated against real book rows before the headline micro-price result is believed; the MID-only arm can ship first.
- Complement-residualization assumes the basket is complete and fresh at both t0^- and t0+tau; on thin events a rarely-quoted complement leg makes resid largely forward-filled and a 'lead-lag' could be a forward-fill/staleness artifact. Mitigated by freshness-gating the complement and conditioning R on max_leg_staleness_s, but some stale-complement contamination survives. The residualization beta / basket-weighting (equal vs volume-weight) is a free parameter that can move the result -- report the sensitivity arm.
- Triggers cluster inside fast in-play runs (one move fires many correlated triggers); if the block bootstrap blocks at the wrong granularity (trigger vs episode vs event) SEs are understated and a spurious signal can clear 2 SE. Episode-level (not trigger-level) blocking is required and is itself a judgment call.
- Event-response and Hayashi-Yoshida measure subtly different objects (a conditional directional expectation vs a symmetric covariance over return intervals); the conservative sign-agreement requirement could call a genuine effect with a complex lag profile 'inconclusive' (a false negative), and there is no tie-breaker beyond the controls.
- Two aggressive spread crossings (entry + exit) may swamp a small catch-up edge: with median spread 0.05, if predicted B catch-up is only ~1-2 ticks the round-trip spread cost likely dominates and the honest verdict is NOT TRADABLE; the theta threshold (predicted move > full spread + 2 ticks) is doing heavy lifting and risks selecting an overfit tail. Reflexive liquidity makes q_max_B and capacity optimistic (depth may vanish on contact; crossing a thin leg may partly self-cause the catch-up).
- Survivorship: the cohort is clean-resolving, fully-quoted, liquid events (resolutions snapshot point-in-time 2026-06-10), biasing toward exactly the events where price discovery is fastest and lead-lag smallest -- a measured null may not generalize to thinner/disputed/voided events, and a measured signal may be concentrated in one news event (e.g. a single election). Report top-event / top-neg_risk_market_id concentration. Silent WebSocket drops with no connection_event still leak into 'no reaction yet' intervals despite the live-gate and survival censoring. ASOF forward-fill correctness on the ~10% non-monotonic-ts tail and the n=17 leg tail was not load-tested for the n^2 pairwise expansion.
