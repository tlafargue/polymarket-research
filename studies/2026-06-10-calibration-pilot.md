# Favorite-longshot calibration: pilot (2026-06-10)

**Question:** do Polymarket prices at a fixed horizon before resolution
match realized outcome frequencies?

## Cohort & method

- 2,000 binary markets, volume $10k–$1M, resolved 2026-05-01 → 2026-06-10
  (biggest first within the band; predominantly short-duration
  sports/crypto markets; that is what resolves at this rate).
- Price source: data-api trades (4.26M trades). Last trade at or before
  `resolved_at − horizon`, both tokens normalized to the token-0 price.
- 11% of markets hit the 3,000-trade offset cap; markets whose reachable
  window doesn't extend past the horizon are **excluded as censored**
  (n per horizon below), not snapped at a later price.
- Buckets of 0.1; 95% Wilson intervals. Voided/tied (0.5-payout)
  markets excluded.

Reproduce: `uv run python -m pmr.studies.calibration --horizon "24 hours" --buckets 10`
(tables under `data/studies/`).

## Result: no exploitable miscalibration at these horizons

Realized rates sit on or near the diagonal in every bucket, and the
95% interval covers the mean price in nearly all of them.

24h horizon (n = 1,539 after censoring):

| price bucket | n | mean price | realized | Wilson 95% |
|---|---|---|---|---|
| 0.0–0.1 | 344 | 0.015 | 0.020 | 0.010–0.041 |
| 0.1–0.2 | 57 | 0.150 | 0.123 | 0.061–0.232 |
| 0.2–0.3 | 87 | 0.247 | 0.276 | 0.193–0.378 |
| 0.3–0.4 | 161 | 0.356 | 0.304 | 0.239–0.379 |
| 0.4–0.5 | 290 | 0.450 | 0.445 | 0.389–0.502 |
| 0.5–0.6 | 241 | 0.538 | 0.527 | 0.464–0.589 |
| 0.6–0.7 | 123 | 0.644 | 0.634 | 0.546–0.714 |
| 0.7–0.8 | 79 | 0.737 | 0.722 | 0.614–0.808 |
| 0.8–0.9 | 53 | 0.845 | 0.755 | 0.624–0.851 |
| 0.9–1.0 | 104 | 0.974 | 0.952 | 0.892–0.979 |

Weak favorite-longshot-shaped deviations exist (0.3–0.4 priced 0.356
realizing 0.304; 0.8–0.9 priced 0.845 realizing 0.755) but none clear
their interval, and the pattern flips sign across horizons (at 6h the
0.1–0.2 bucket realized *above* its price). At 1h the mass is almost
entirely in the extreme buckets (markets are decided) and those are
beautifully calibrated: 0.9–1.0 priced 0.995, realized 0.994.

## Caveats: why this is not the final word

1. **Cohort is one month of mostly sports/crypto.** Classic
   favorite-longshot bias is documented for long-dated political/event
   markets; those resolve too rarely to dominate a 40-day window.
2. **Censoring correlates with activity.** Markets excluded at 24h are
   the most-traded ones near resolution; if mispricing concentrates
   there, we excluded it.
3. Trade prices, not mids: last trade can sit on either side of the
   spread (adds noise, shouldn't add bias).
4. No category/duration splits yet at this n.

## Next

- Extend cohort backwards (volume bands + earlier resolution months);
  fetch is resumable, rate-limited, ~30 min per 2k markets.
- Split by event category and market duration.
- For the tick-archive window (May 10+), redo with true mid-quotes from
  minute bars instead of trade prints.

## Addendum 2026-06-11: Mar–Apr cohort added (n trebled)

With the `marapr-2026` cohort (+4,000 markets, +8.0M trades; same
volume band, resolved 2026-03-01 → 2026-05-01), the 24h table over
both cohorts (n = 4,512 after censoring) tightens onto the diagonal:
every bucket's realized rate falls inside its 95% Wilson interval,
and the residuals flip sign across buckets (0.1–0.2 realized 0.181 vs
priced 0.151; 0.3–0.4 realized 0.318 vs priced 0.352). Conclusion
unchanged and stronger: no exploitable favorite-longshot bias in
$10k–$1M markets resolved Mar–Jun 2026 at 1h–24h horizons.
