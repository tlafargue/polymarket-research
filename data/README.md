# Study output tables

Small, final output tables backing the published writeups and articles.
The raw inputs (tick archive, trade backfills, fill tape) are private and
permanently out of scope for this repo.

| file | rows | produced by | what it is |
|---|---|---|---|
| `calibration_trades_1hour_10b.parquet` | 10 | `reproduce/calibration.py` (trades source) | Per-bucket calibration at the 1-hour horizon, combined Mar–Jun 2026 cohorts |
| `calibration_trades_6hours_10b.parquet` | 10 | same | Same, 6-hour horizon |
| `calibration_trades_24hours_10b.parquet` | 10 | same | Same, 24-hour horizon (n = 4,512 markets; the article chart) |
| `wallet_skill_splithalf.parquet` | 6,119 | `reproduce/wallet_skill.py` (then anonymized) | Per-wallet split-half edge (period A vs B), qualifying wallets only; anonymized IDs |
| `negrisk_cohort.parquet` | 34,959 | private NegRisk pipeline | Per-event NegRisk cohort (legs, winner sum, volume, resolution status) |
| `negrisk_legs.parquet` | 245,477 | same | Per-leg NegRisk map (asset, outcome, winner, resolution time) |
| `negrisk_violations_buy.parquet` | 103 | same | Buy-side sum-to-one violation episodes (pre-freshness-gate) |
| `negrisk_violations_buy_2026-06-15_2026-06-17.parquet` | 103 | same | Buy-side episodes, dated window |
| `negrisk_violations_sell_2026-06-15_2026-06-17.parquet` | 263 | same | Sell-side episodes, dated window |

## Schemas

**calibration_trades_{1hour,6hours,24hours}_10b.parquet**
`bucket:int32, bucket_lo:double, bucket_hi:double, n:int64, mean_price:double,
realized_rate:double, wilson_lo:double, wilson_hi:double`
One row per 0.1-wide price bucket. `mean_price` is the average last-trade
price at the horizon before resolution; `realized_rate` the share resolving
YES; `wilson_lo/hi` a 95% Wilson interval on the realized rate.

**wallet_skill_splithalf.parquet**
`wallet:string, edge_a:double, edge_b:double, na:int64, nb:int64, ga:double,
gb:double, maker_frac:double, total_pnl:double`
`edge_x` = fee-inclusive P&L vs resolution / gross notional in period x
(A: 2026-06-10→06-21, B: 06-22→07-03); `na/nb` resolved-market counts;
`ga/gb` gross notional; `maker_frac` maker share of notional.

The `wallet` column holds anonymous IDs (`wallet_0001` … `wallet_6119`),
assigned by first-half dollar P&L (`edge_a × ga`) descending; `wallet_0001`
is the top first-half earner. On-chain addresses were replaced because
publishing a ranked P&L leaderboard of identified individuals isn't necessary
for verification: every numeric result in the article and study (the decile
transition, the rank correlation, the >$10k cohort and its dollar totals)
reproduces from this anonymized table via `reproduce/verify_stats.py`. A
reader who wants the identified version can rebuild it from public chain data
with the pipeline in `reproduce/`; that is the intended verification path.

**negrisk_cohort.parquet**
`event_id, n_legs, winner_sum, first_start, last_resolved,
neg_risk_market_id, uma_resolution_status, event_volume, leg_count_bucket`

**negrisk_legs.parquet**
`event_id, asset_id, condition_id, outcome, tick_size, winner, start_date,
resolved_at, leg_volume`

**negrisk_violations_*.parquet**
Episode-level sum-to-one violations: `event_id, side, n_legs,
leg_count_bucket, start_ts, end_ts, duration_s, n_ticks, threshold, max_edge,
mean_edge, twmean_edge, edge_at_start, max_leg_staleness_s, n_snapshot_legs,
neg_risk_market_id, resolved_at, uma_resolution_status` (+ on the buy files:
`l_total_s, edge_at_act, survives_latency, r_raw, hold_days, r_ann,
passes_hurdle`). These are the PRE-gate episodes; the study's point is that
the freshness gate kills them.
