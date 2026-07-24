"""Favorite-longshot calibration: market price vs realized outcome.

For each resolved outcome token, take its last traded price at fixed
horizons before resolution (price snapshot = last point at or before
resolved_at - horizon) and compare price buckets against the realized
payout frequency. Perfectly calibrated markets put the points on the
diagonal; the classic favorite-longshot bias shows up as longshots
(low price) resolving YES less often than their price implies and
favorites resolving more often.

Inputs: <data-root>/backfill/{clob_prices,data_api_trades}/ + resolutions.parquet.
Output: <data-root>/studies/calibration_<horizon>.parquet with per-bucket
counts, mean price, realized rate, and a 95% Wilson interval.

NOTE (public repo): this is the study module from the private research
repo with one adaptation — the private `pmr.config` settings loader is
replaced by the PMR_LOCAL_DATA_ROOT env var (default ./data). The raw
inputs it reads (per-market trade backfill, resolutions snapshot) are
NOT included in this repo; see reproduce/README.md. The published
per-bucket OUTPUT tables are in data/.

Measurement only — no strategy claims here. Note the price series is
hourly fidelity, so "price at horizon" is stale by up to an hour, and
0.5-payout (voided/tied) markets are EXCLUDED: they are resolution
artifacts, not probability outcomes.
"""

from __future__ import annotations

import os
from pathlib import Path

import duckdb

LOCAL_DATA_ROOT = Path(os.environ.get("PMR_LOCAL_DATA_ROOT", "./data"))

CALIBRATION_SQL = """
WITH snap AS (
    SELECT
        p.asset_id,
        arg_max(p.price, p.ts) AS price_at_horizon,
        max(p.ts)              AS snap_ts
    FROM read_parquet($prices_glob) p
    JOIN read_parquet($resolutions) r USING (asset_id)
    WHERE r.payout_known
      AND r.payout IN (0.0, 1.0)
      AND r.resolved_at IS NOT NULL
      AND p.ts <= r.resolved_at - $horizon::INTERVAL
    GROUP BY p.asset_id
),
joined AS (
    SELECT
        s.price_at_horizon,
        r.payout,
        r.volume_num,
        r.neg_risk,
        least(floor(s.price_at_horizon * $n_buckets)::INT, $n_buckets - 1)
            AS bucket
    FROM snap s
    JOIN read_parquet($resolutions) r USING (asset_id)
    WHERE s.price_at_horizon BETWEEN 0 AND 1
)
SELECT
    bucket,
    bucket * 1.0 / $n_buckets                       AS bucket_lo,
    (bucket + 1) * 1.0 / $n_buckets                 AS bucket_hi,
    count(*)                                        AS n,
    avg(price_at_horizon)                           AS mean_price,
    avg(payout)                                     AS realized_rate,
    -- 95% Wilson score interval on the realized rate
    (avg(payout) + 1.92/count(*)
        - 1.96 * sqrt((avg(payout)*(1-avg(payout)) + 0.9604/count(*))/count(*)))
        / (1 + 3.8416/count(*))                     AS wilson_lo,
    (avg(payout) + 1.92/count(*)
        + 1.96 * sqrt((avg(payout)*(1-avg(payout)) + 0.9604/count(*))/count(*)))
        / (1 + 3.8416/count(*))                     AS wilson_hi
FROM joined
GROUP BY bucket
ORDER BY bucket
"""


# Trades-sourced variant (data-api): one observation per binary market.
# Both tokens' trades are normalized to the token-0 price (1 - p for the
# other side) — using tokens as independent observations would count
# every market twice with perfectly mirrored values. Markets whose
# reachable trade window does not extend past the horizon (offset cap)
# are excluded as censored rather than snapped at a biased later price.
TRADES_CALIBRATION_SQL = """
WITH res0 AS (
    SELECT condition_id, payout, resolved_at
    FROM read_parquet($resolutions)
    WHERE outcome_index = 0
      AND payout_known
      AND payout IN (0.0, 1.0)
      AND resolved_at IS NOT NULL
      AND condition_id IN (
          SELECT condition_id FROM read_parquet($resolutions)
          GROUP BY condition_id
          HAVING count(*) = 2
      )
),
eligible AS (
    SELECT m.condition_id
    FROM read_parquet($meta_glob) m
    JOIN res0 USING (condition_id)
    WHERE m.oldest_ts <= res0.resolved_at - $horizon::INTERVAL
),
snap AS (
    SELECT
        t.condition_id,
        arg_max(
            CASE WHEN t.outcome_index = 0 THEN t.price ELSE 1 - t.price END,
            t.ts
        ) AS price_at_horizon
    FROM read_parquet($trades_glob) t
    JOIN res0 USING (condition_id)
    JOIN eligible USING (condition_id)
    WHERE t.ts <= res0.resolved_at - $horizon::INTERVAL
    GROUP BY t.condition_id
),
joined AS (
    SELECT
        s.price_at_horizon,
        r.payout,
        least(floor(s.price_at_horizon * $n_buckets)::INT, $n_buckets - 1)
            AS bucket
    FROM snap s
    JOIN res0 r USING (condition_id)
    WHERE s.price_at_horizon BETWEEN 0 AND 1
)
SELECT
    bucket,
    bucket * 1.0 / $n_buckets                       AS bucket_lo,
    (bucket + 1) * 1.0 / $n_buckets                 AS bucket_hi,
    count(*)                                        AS n,
    avg(price_at_horizon)                           AS mean_price,
    avg(payout)                                     AS realized_rate,
    (avg(payout) + 1.92/count(*)
        - 1.96 * sqrt((avg(payout)*(1-avg(payout)) + 0.9604/count(*))/count(*)))
        / (1 + 3.8416/count(*))                     AS wilson_lo,
    (avg(payout) + 1.92/count(*)
        + 1.96 * sqrt((avg(payout)*(1-avg(payout)) + 0.9604/count(*))/count(*)))
        / (1 + 3.8416/count(*))                     AS wilson_hi
FROM joined
GROUP BY bucket
ORDER BY bucket
"""


def run_trades_calibration(
    horizon: str = "24 hours",
    n_buckets: int = 20,
    data_root: Path | None = None,
) -> Path:
    root = data_root or LOCAL_DATA_ROOT
    trades_dir = root / "backfill" / "data_api_trades"
    out_dir = root / "studies"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"calibration_trades_{horizon.replace(' ', '')}_{n_buckets}b.parquet"

    con = duckdb.connect()
    con.execute(
        f"COPY ({TRADES_CALIBRATION_SQL}) TO '{out}' (FORMAT parquet)",
        {
            "trades_glob": str(trades_dir / "*" / "trades-*.parquet"),
            "meta_glob": str(trades_dir / "*" / "meta-*.parquet"),
            "resolutions": str(root / "backfill" / "resolutions.parquet"),
            "horizon": horizon,
            "n_buckets": n_buckets,
        },
    )
    return out


def run_calibration(
    horizon: str = "24 hours",
    n_buckets: int = 20,
    data_root: Path | None = None,
) -> Path:
    root = data_root or LOCAL_DATA_ROOT
    prices_glob = str(root / "backfill" / "clob_prices" / "prices-*.parquet")
    resolutions = str(root / "backfill" / "resolutions.parquet")
    out_dir = root / "studies"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"calibration_{horizon.replace(' ', '')}_{n_buckets}b.parquet"

    con = duckdb.connect()
    con.execute(
        f"COPY ({CALIBRATION_SQL}) TO '{out}' (FORMAT parquet)",
        {
            "prices_glob": prices_glob,
            "resolutions": resolutions,
            "horizon": horizon,
            "n_buckets": n_buckets,
        },
    )
    return out


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--horizon", default="24 hours")
    parser.add_argument("--buckets", type=int, default=20)
    parser.add_argument(
        "--source", choices=["trades", "clob_prices"], default="trades"
    )
    args = parser.parse_args()
    run = run_trades_calibration if args.source == "trades" else run_calibration
    out = run(args.horizon, args.buckets)
    print(duckdb.sql(f"SELECT * FROM '{out}'").df().to_string(index=False))


if __name__ == "__main__":
    main()
