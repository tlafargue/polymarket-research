# Liquidity-rewards farming: the quiet tail, first positive gate in 14 probes (2026-07-04)

**Question:** Polymarket pays ~$203k/day in liquidity rewards (formula
verified; see the 2026-07-03 recon). Contested pools dilute to nothing and
getting filled is still toxic (rebates ≈0.05¢/share vs 9–13¢ conditional
toxicity; the MM kill-shot survives the Feb-2026 fee regime). Is there a
segment where the pool is collectable *without* being filled?

**Answer: yes. A persistent, uncontested tail of freshly-listed niche
markets, worth ~$10–13k/day at sole-quoter share, against measured fill
risk of a few hundred $/day.** This is the first gate in fourteen probes
that opens instead of closing. It is an operations business, not an alpha
call: the moat is breadth + freshness, not intelligence.

## The measurement chain

1. **Full reward-config snapshot** (8,391 markets, $200.5k/day) + per-market
   `market_competitiveness` + order books for all reward-eligible markets +
   Gamma volume/tokens. (`scripts/fetch_{rewards_snapshot,competitiveness,rewarded_books,gamma_enrich}.py`)
2. **Overlay v2** (single snapshot): contested pools → median quoter share ~0
   and negative net; **2,106 markets had zero quotes inside the scoring band
   and ≈zero volume, $29.6k/day of pools**. (`scripts/rewards_overlay_v2.py`)
3. **Persistence across 5 book snapshots over 19h** (4-hourly resampler):
   **1,460 markets never showed a competing in-band quote, $12.8k/day** of
   pools at sole-quoter share ≈ 1.0 (p10 = 1.0). Contested stayed contested
   (3% churn); the segmentation is structural.
4. **Fill/pickoff risk measured from trades, not quotes.** (A first-pass
   archive study counted BBO mid-jumps; rejected: quote flicker fills
   nobody, and it sampled the wrong regime.) 14-day trade tape for the 1,460:
   median 17 trades/14d; 288 markets had ZERO trades ($2.9k/day of pools);
   band-crossing jumps (>1.5¢ trade-to-trade) at 3¢ assumed excess ×
   min_size resting → pickoff cost **$40/day on the top-100** selection,
   $565/day on top-600. Selection (net>0): top-100 ≈ **$5.8k/day on $3.5k
   capital**; top-600 ≈ **$10.1k/day on $49k**. (`scripts/cohort_trades_recent.py`)

## Why this money is unclaimed (the composition finding)

The top pools are **days-old niche listings**: esports props (EWC Dota-2),
lacrosse all-star skills contests, Bosnia's next chairman, a Norfolk PCC
by-election, album-feature novelty markets, with $70–107/day pools,
min_size 20–100 shares, mids ~0.4–0.6. Polymarket seeds pools on new
listings to bootstrap liquidity; professional farmers concentrate on large
contested pools; nobody runs the breadth/freshness operation for the $70/day
tail. **The edge is a flow, not a stock**: pools normalize or die as markets
age, so the operation is a daily scan-quote-rotate loop.

## Risks, honestly ranked

1. **Event-reveal pickoff** (the real one): a niche market's information
   arrives as a lump (tracklist drops, contest concludes); a resting quote
   is picked off on the way to 0/1. 14-day history of a 9-day-old market
   cannot price this. Mitigations: (a) the arithmetic: one day of pool
   ($70–107) exceeds the worst single min-size pickoff (100sh × ≤50¢ ≈ $50);
   (b) the hard rule: **pull quotes T-24h before the event/resolution
   window**: non-negotiable ops discipline.
2. **The in-game multiplier `b` and payout edge cases are unverified**: the
   docs don't publish `b`'s value or empty-book midpoint mechanics. Modeled
   share=1.0 could be haircut by scoring subtleties only a live pilot
   reveals. This is THE reason to pilot small before scaling.
3. **Mid <$0.10 / >$0.90 markets score only strictly two-sided**: selection
   already skews to mid-priced markets (0.4–0.6), limiting exposure.
4. **Capacity/decay**: $10–13k/day is the whole tail *today*; a competent
   competitor bot replicates the scan in a week if it becomes visible. Treat
   observed $/day as perishable.

## Verdict: GO for a bounded pilot

Recommended: **paper-score for ~3 days** (simulate quotes against the
resampler + rewards-earned API), then a **live pilot: ~$2–5k across the
top-50–100 selection at min_size**, hard T-24h pull rule, daily freshness
rescan, kill-switch at first week net < 50% of model. A live pilot needs a
funded wallet + CLOB L2 keys (operator decision + setup). The pilot's
purpose is to measure the model-vs-realized gap (esp. risk #2), not to
make money yet.

Artifacts: `data/scratch/rewards/{overlay_v2_2026-07-03.parquet,
books_snap_*.parquet, cohort_trades_14d.parquet, pilot_selection.parquet}`.
Reproduce: fetchers → `rewards_overlay_v2.py` → resampler →
`cohort_trades_recent.py` → selection block in the session log.

## Addendum 2026-07-07: paper-scoring readout: PAPER CASE CLOSES POSITIVE

Three days of zero-capital measurement (`scripts/paper_score_step.py` 2-h
rounds ×34; `scripts/fine_paper_sim.py` 1-min rounds ×594):

- **Accrual is real but decays without rotation:** static top-600 pace
  fell $6.5k → $3.4k/day over 3 days (~⅓ of markets resolve/lose pools
  per day). The strategy is a daily fresh-listing rotation business.
- **The frozen-quote pickoff scare was artifact:** the 2-h model charged
  ~$120k/day of "crossings"; the 1-min requoter (fine sim v2, fixed
  instrumentation after finding data-api ignores `start` with `market=`)
  took **15 fills / −$40 over ~10 h** against **+$994 accrual** on the
  static top-100; fill cost ≈ 4% of accrual. Net ≈ **+$2.3k/day pace on
  ~$3.5k capital** (static; rotation should raise the base).
- Caveats: ~10 h fine window (euro-night-skewed); sole-quoter share and
  payout mechanics still model-only; **the remaining unknown is whether
  PM's sampler actually pays these configurations**, which only a live
  pilot answers.

**Recommendation stands, upgraded: fund the small pilot** ($2–5k, top-100
at min-size, minute requoting, T-24h pull rule, kill-switch at week-one
realized < 50% of model). Operator gate: funded wallet + CLOB L2 keys.
