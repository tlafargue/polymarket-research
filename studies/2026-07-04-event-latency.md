# PM repricing latency on scheduled macro prints: a two-speed venue (2026-07-04)

**Question (idea-1 gate, leg 1):** how fast does Polymarket reprice when
scheduled, machine-readable information drops (CPI/FOMC/PCE/NFP), measured
tick-level against the fastest venue in the world (Binance BTC perp)?

**Answer: Polymarket is two venues in one.** Its crypto fast lane (5-min
up/down markets) reprices in **11–840 ms**: professionally wired, no
window. But the **direct-subject macro markets** (the market *about* the
released number) took **3–98 seconds** to travel **40–60¢**:

| market (event) | move in 10 min | PM first reaction | Binance |
|---|---|---|---|
| "June unemployment 4.3%?" (NFP 07-02) | **60¢** | **3.3 s** | 0.14 s |
| "US adds 100–150k jobs?" (NFP 07-02) | **40¢** | **11.1 s** | 0.14 s |
| "Fed no change after July mtg?" (NFP 07-02) | 4¢ | 13.0 s | 0.14 s |
| "Fed rate hike in 2026?" (FOMC 06-17) | 10¢ | 29.8 s | 0.03 s |
| "BTC dip to $57.5k in June?" (FOMC 06-17) | 3.4¢ | 25.8 s | 0.03 s |
| BTC/ETH 5-min up/down (all events) | ~50¢ (binary) | **0.01–0.84 s** | 0.03–0.14 s |

Median PM reaction on moved markets: 7.2 s (p10 0.09 s, p90 29.8 s) vs
Binance 35 ms. Four events, 2026-06-10→07-02, ~40k PM BBO ticks aligned to
ms-stamped perp tapes. (CPI 06-10 is Binance-only; the archive's first
day started after 12:30 UTC.)

## What this means

1. **No "PM leads" on scheduled prints, as expected.** The idea-1 thesis
   (PM as the *fast* feed) applies to counting/reading events (election
   nights), not machine-readable releases. This study built and validated
   the alignment machinery for November.
2. **The surprise: a PM-LAGS window that looks tradable.** A taker that
   parses the release (or simply uses Binance's 30 ms move as the trigger)
   has **seconds to tens of seconds** to hit stale quotes on the
   direct-subject markets before 40–60¢ repricing completes. This is three
   orders of magnitude larger than the sub-1% gaps that killed every
   previous lead-lag idea. Why it persists: niche bucket markets
   (unemployment-rate buckets, NFP ranges), modest capacity, and the need
   for release-parsing infrastructure; the fast crowd wires the crypto
   lane, not "will unemployment be 4.3%".

## What is NOT yet established (next leg before any verdict)

- **react_s is first threshold-crossing, not fill-able edge.** The 60¢
  move's *profile* matters: how much depth was actually resting at what
  prices at T+2s, T+10s, T+30s? A depth-resolved taker simulation from the
  archive's full book stream (pessimistic: cross spread, walk the ladder,
  43 bp taker fee, realistic 1–2 s trigger latency) is the decisive next
  study. n is small (2 events with big direct-subject moves in-window);
  ~8 scheduled prints/month accumulate quickly, and the July prints can be
  captured live at tick level with the existing harness.
- Capacity is bounded by pre-release depth in bucket markets; plausibly
  $100s–$1000s per print, an income stream not a fund strategy.

## Addendum (same day): depth-resolved taker sim: window is real in TIME, empty in SIZE

L2 reconstruction (book snapshots + price_change deltas) for the 8
direct-subject movers; pessimistic taker (half displayed size, ≥5¢ edge
vs T+10min mid, 43 bp fee), triggers at 1/2/5/10/30 s:

| trigger | total capture (all markets, both events) |
|---|---|
| 1–2 s | **$85** (best market: "Fed hike 2026", $69 on $336 notional) |
| 5–10 s | $70 |
| 30 s | $37 |

The 60¢ unemployment-market move had **zero** qualifying resting asks
even at +5 s; whatever sat there was swept or pulled within ~2 s. The
slow mids are a **liquidity vacuum being cautiously refilled, not stale
size waiting to be taken.** At ~8 prints/month the gross ceiling is a few
hundred $/month; the print-taker strategy is **dead**; no build.

What survives: the mechanism finding (macro-subject books are
seconds-slow AND paper-thin; "efficiency" here is achieved by absence of
liquidity, not by speed), and the validated end-to-end machinery
(event map → hour/minute-scoped archive extraction → L2 reconstruction →
ms-aligned external tapes) which is exactly what the election-night
PM-as-signal thesis needs in November. (`scripts/print_taker_sim.py`,
`data/scratch/eventlead/taker_sim.parquet`; NFP/Fed-2026 markets were
still in UMA windows, so terminal = T+10min mid.)

## Reproduce

`scripts/event_lead_analysis.py` (event map from the recon workflow →
`data/scratch/eventlead/event_map.json`; Binance daily aggTrades zips;
hour-scoped archive globs, primary tree + secondary day-1 fallback). Artifacts:
`data/scratch/eventlead/{reactions.parquet, pm_ticks_*.parquet,
*-aggTrades-*.parquet}`. Gotchas hit: `::TIMESTAMP` localizes TIMESTAMPTZ
(set `TimeZone='UTC'`); archive day 1 (06-10) starts mid-day.
