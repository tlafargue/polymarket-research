# In-play PM vs sharp divergence: pilot (2026-06-27)

**Question:** during a live match, does Polymarket's price diverge from the
sharp book enough to trade, and does one venue lead the other? (Pre-match 1X2
was already shown efficient; in-play is the one regime that finding doesn't
cover.)

**Answer (2-match pilot): no clear in-play edge.** PM tracks the sharp line to
**~0.9% mean** in-play and forecasts outcomes **as well or better** than the
book. The only whiff of structure is a weak hint that the **sharp book leads PM
by ~1 minute**: too faint and coarse on this sample to call real or tradable.

## Setup

First run of the live in-play capture harness (`pmr.forecast.capture`): PM live
1X2 touch (public Gamma) + sharp de-vigged probabilities (the-odds-api,
Pinnacle/consensus over ~24 books), polled together every **60 s** and
time-aligned. Captured the two World Cup matches that kicked off 19:00 UTC:
**Croatia–Ghana** and **Panama–England**, ~130 in-play polls each (full match +
stoppage). 780 aligned in-play PM↔sharp snapshots.

## Result

**Divergence** (|PM mid-implied prob − sharp prob|, per outcome per poll):

| regime | n | mean \|gap\| | p90 \|gap\| |
|---|---|---|---|
| pre-match | 2,796 | 0.65% | 1.31% |
| **in-play** | 780 | **0.89%** | 1.71% |

The gap widens only marginally in-play and stays **well under 1%**: far below
PM's spread + the book's vig, so neither a one-sided fade nor a two-venue arb
clears costs.

**Forecast quality in-play** (Brier vs realized outcome, 780 snapshots):
PM **0.0598** vs sharp **0.0620**: PM marginally *better*, on both matches
(Croatia–Ghana 0.108 vs 0.110; Panama–England 0.012 vs 0.014). PM is at least
as sharp as the book live, not just pre-match.

**Lead-lag** (corr of PM prob change vs sharp change at lag; −lag = sharp leads):
peaks at **lag −1 = +0.11** (sharp's prior-minute move weakly predicts PM's next
move), ~0 at lag 0 and +1. A faint sign the book leads PM by ≲60 s.

## Verdict & caveats

Consistent with the whole project: **PM is efficient in-play too** (on this
pilot). The lead-lag hint is the only thread, and it is heavily caveated:

- **2 matches only.** In-play Brier is dominated by these two specific games
  (one a heavy, predictable favorite). n = 15 lead-lag series. Not significant.
- **60 s sampling cannot resolve the lead-lag.** Goals move prices in *seconds*;
  a sub-minute book→PM lead would be invisible here, and even the measured +0.11
  could be coarse-sampling noise. Resolving it needs tick-level capture.
- **The exploitable magnitude is sub-1%.** Even if sharp leads PM, the catch-up
  is smaller than PM's spread; likely untradable by a taker.
- **Budget:** the-odds-api free tier is 500 req/mo (~120 per 2-h match window),
  so ~1 match-day/month at 60 s; it cannot fund fine-grained, multi-match
  capture. (199 credits left after this pilot.)

## Next (to actually settle the lead-lag)

1. **More match-days**: accumulate ≥20–30 in-play matches for any statistical
   power (the harness + `scripts/capture_inplay.py` are ready; fire on match days).
2. **Tick-level sharp capture**: Betfair Exchange streaming (free, delayed) gives
   sub-second in-play prices, the right tool to resolve a ≲60 s lead-lag; the
   the-odds-api 60 s feed cannot. (Adapter to add.)
3. Only if a fast, real, ≥cost lead-lag appears: a pessimistic taker backtest.

Reproduce: `scripts/capture_inplay.py` (capture) → `scripts/inplay_divergence.py`
(analysis). Data: `data/scratch/forecast/inplay_wc_0627/`.
