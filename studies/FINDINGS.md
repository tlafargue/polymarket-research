# Polymarket research: findings & how to use this repo

One page tying together what this project measured, what it concluded, and how
to reuse the tooling. Individual studies are in this directory. (The internal
strategic direction memo is not included in this repo.)

## Bottom line

**Ten probe families for a trading edge; zero scalable edges** (the one gate that opened, the liquidity-rewards quiet tail, was live-piloted with real money in a separate private execution repo and closed: payouts verified at a stable 0.70× model, but the pickoff tail structurally outruns the collectable pool at min-size; see probe 10) (taker,
arbitrage, or maker). Polymarket's liquid order book is efficient to within its
adversely-selected spread. **Recommendation: this is a research tool, not a
trading bot.** The only directions that could change that verdict require
leaving the order-book microstructure entirely (a forecasting model that beats
the price; cross-venue pricing; latency infrastructure we cannot validate on
this archive).

## The eight probes

| # | Edge tested | Result | Writeup |
|---|---|---|---|
| 1 | Favorite–longshot calibration (liquid $10k–$1M) | null: on the diagonal | 2026-06-10-calibration-pilot.md |
| 2 | NegRisk sum-to-one static arb | null: apparent 78¢ gaps are stale-quote artifacts | 2026-06-19-negrisk-sum-to-one.md |
| 3 | Cross-market lead-lag | null: co-movement is contemporaneous (≤250 ms), ~0.1¢ | 2026-06-19-negrisk-leadlag.md |
| 4 | Thin-market ($500–$8k) calibration | null: also on the diagonal | direction-memo addendum (memo not included in this repo) |
| 5 | Resolution-convergence | **wrong sign**: near-certain bands resolve *below* ask; the gap pays the ~0.5% void tail | direction-memo addendum (memo not included in this repo) |
| 6 | New-listing price discovery | dead: no gross drift; 98¢ placeholder spreads | direction-memo addendum (memo not included in this repo) |
| 7 | Market-making (passive touch) | dead: adverse-fill selection ⇒ −0.33¢/share in tight books (84% of volume) | 2026-06-22-market-making-killshot.md |
| 8 | (MM verification: replicate / rescue / stress / wide-book) | confirmed dead; no scalable niche | same |
| 9 | Liquidity-rewards quiet tail (paper) | **opened**: ~$10–13k/day uncontested pools at modeled sole-quoter share | 2026-07-04-rewards-quiet-tail.md |
| 10 | Rewards quiet tail (LIVE micro-pilot, real money) | **closed**: payouts real at 0.70× model (2 days, stable); economics falsified: pickoff tail −$18.3 vs +$7.5 rewards in 40h; safe universe empty | 2026-07-09-rewards-pilot-live.md |

The recurring lesson: **the obvious "edges" are spread, survivorship, look-ahead,
stale quotes, or adverse selection**: each evaporates under an honest fill /
freshness / cost model. The freshness gate (NegRisk) and the queue-aware fill
model (market-making) are the two places where a naive +¢ "edge" flipped to a
real null/negative once modeled correctly.

## Data-platform truths learned (constrain any future work)

- **The tick (order-book) stream is the unique, un-backfillable asset.** Public
  APIs do not retain historical quotes; CLOB `prices-history` is empty for
  markets resolved more than days ago, Data-API trades are offset-capped at
  3000/market. (`price-history-not-backfillable`)
- **Capture is ~97%** of the active universe per box (re-baselined
  CAPTURE_STUDY_2026-06-17); the earlier "~6% coverage" was a since-fixed
  collector bug.
- **Archive layout: 3 collector trees + daily compaction.** Two deep primary
  collector trees (use these) plus one thin, retired secondary tree. Each day
  is compacted into a sibling `*-rollup/` prefix and
  the minute sources deleted, so **reads must be rollup-aware** (this repo now
  is; see `pmr.catalog.bind_events`). (`archive-layout-rollup-trees`)
- **`received_at` is a ~12 s batch-write delay, not wire latency**, so this
  archive cannot time true sub-minute latency; microstructure is ordered on
  `ts` only. (`received-at-batch-delay`)

## How to reuse the tooling

- `pmr.catalog.connect()` + `bind_events(con, start, end, event_types=…)`:
  rollup-aware, deep-stream, date-scoped `events` view. **The correct front
  door** (an all-time view is not a cheap correct operation here).
- `pmr.backfill.{resolutions,data_api_trades,clob_prices}`: Gamma keyset
  resolutions (P&L ground truth), data-api trades, CLOB price history.
- `pmr.silver.{bars,negrisk}`: minute bars; per-leg BBO + L2 depth
  (`book.levels`, parsed with side ∈ {bid,ask}).
- `pmr.studies.{calibration,negrisk,negrisk_leadlag}`: calibration with Wilson
  CIs; NegRisk violation detector with the basket-completeness/freshness gate;
  event-response lead-lag estimator.
- `scripts/mm_fillmodel.py`: queue-aware maker fill model (front/back/pro-rata).
- Discipline baked in: resolutions are P&L ground truth; pessimistic fills
  (cross the spread, depth-cap, freshness-gate); measurement before prediction.

## What would change the verdict

Re-running anything in the microstructure family will not. A genuinely
different angle would: (a) **forecasting alpha**, a model that predicts
outcomes better than the price using information beyond the book, backtested
here against resolution ground truth; (b) **cross-venue** mispricing vs
Kalshi/sportsbooks (needs external feeds); (c) **latency infrastructure** (needs
real send/ack instrumentation the archive lacks). All are new projects, not
extensions of this one.
