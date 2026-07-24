"""Wallet-skill stage 1: normalize the fill tape into per-order legs, join
resolutions, produce wallet-market P&L.

Event semantics (verified against data-api rows): each OrderFilled row is one
ORDER's fill; `maker` topic = the order's owner. The owner GAVE maker_asset
and RECEIVED taker_asset. asset_id '0' = USDC:
  maker_asset=0  -> owner BUYS  taker_asset: usdc=maker_filled, shares=taker_filled
  taker_asset=0  -> owner SELLS maker_asset: usdc=taker_filled, shares=maker_filled
Role: the leg whose `taker` field is an exchange contract is the TAKER order;
all other legs are MAKER orders. No pair-dedup needed for positions — every
order-owner appears exactly once per fill.
Timestamps: linear block-time interpolation (1.5s/block anchored at
88,229,743 = 2026-06-10T00:00Z) — +/- seconds, fine for daily P&L.
"""
from __future__ import annotations

import duckdb

con = duckdb.connect()
con.execute("SET memory_limit='10GB'")
con.execute("SET temp_directory='data/scratch/duck_tmp'")
con.execute("SET preserve_insertion_order=false")

EXCHANGES = "('0xe2222d279d744050d28e00520010520000310f59','0xe3333700ca9d93003f00f0f71f8515005f6c00aa')"
ANCHOR_BLOCK, ANCHOR_TS = 88_229_743, "2026-06-10 00:00:00"

con.execute(f"""
CREATE OR REPLACE VIEW legs AS
SELECT
  maker AS wallet,
  CASE WHEN taker IN {EXCHANGES} THEN 'taker' ELSE 'maker' END AS role,
  CASE WHEN maker_asset_id = '0' THEN taker_asset_id ELSE maker_asset_id END AS asset_id,
  CASE WHEN maker_asset_id = '0' THEN 'buy' ELSE 'sell' END AS side,
  CASE WHEN maker_asset_id = '0' THEN taker_filled ELSE maker_filled END / 1e6 AS shares,
  CASE WHEN maker_asset_id = '0' THEN maker_filled ELSE taker_filled END / 1e6 AS usdc,
  fee / 1e6 AS fee_usd,
  TIMESTAMP '{ANCHOR_TS}' + INTERVAL (round((block - {ANCHOR_BLOCK}) * 1.5)) SECOND AS ts,
  block, tx_hash, order_hash, exchange
FROM read_parquet('data/scratch/walletfills/fills_*.parquet')
WHERE maker_asset_id = '0' OR taker_asset_id = '0'
""")

n = con.execute("SELECT count(*), count(DISTINCT wallet) FROM legs").fetchone()
print(f"legs: {n[0]:,} from {n[1]:,} wallets", flush=True)

# resolution map: token -> payout ($1 winner / $0 loser)
con.execute("""
CREATE OR REPLACE TABLE token_payout AS
WITH m AS (
  SELECT condition_id,
         from_json(clob_token_ids_json, '["VARCHAR"]') AS toks,
         from_json(outcome_prices_json, '["VARCHAR"]') AS prices,
         closed_time_raw
  FROM 'data/backfill/markets_closed.parquet'
  WHERE closed AND clob_token_ids_json IS NOT NULL AND outcome_prices_json IS NOT NULL
)
SELECT condition_id,
       toks[i] AS asset_id,
       TRY_CAST(prices[i] AS DOUBLE) AS payout,
       TRY_CAST(closed_time_raw AS TIMESTAMP) AS closed_time
FROM m, LATERAL generate_series(1, len(toks)) AS g(i)
WHERE toks[i] IS NOT NULL AND TRY_CAST(prices[i] AS DOUBLE) IN (0.0, 1.0)
""")
print(f"token_payout: {con.execute('SELECT count(*) FROM token_payout').fetchone()[0]:,} resolved tokens", flush=True)

# wallet x market position P&L on resolved tokens
con.execute("""
CREATE OR REPLACE TABLE wallet_market AS
SELECT l.wallet, tp.condition_id, l.asset_id, tp.payout,
       any_value(l.role) FILTER (l.role='taker') IS NOT NULL AS ever_taker,
       sum(CASE WHEN side='buy' THEN shares ELSE -shares END) AS net_shares,
       sum(CASE WHEN side='buy' THEN -usdc ELSE usdc END) AS net_usdc,
       sum(shares) AS gross_shares,
       sum(usdc) AS gross_usdc,
       sum(CASE WHEN side='buy' THEN shares*(tp.payout) - usdc
                ELSE usdc - shares*(tp.payout) END) AS pnl_vs_resolution,
       count(*) AS n_fills,
       min(l.ts) AS first_fill, max(l.ts) AS last_fill,
       sum(CASE WHEN l.role='maker' THEN shares ELSE 0 END) / nullif(sum(shares),0) AS maker_frac
FROM legs l JOIN token_payout tp USING (asset_id)
WHERE l.ts <= coalesce(tp.closed_time, TIMESTAMP '2100-01-01')
GROUP BY l.wallet, tp.condition_id, l.asset_id, tp.payout
""")
con.execute("COPY wallet_market TO 'data/scratch/walletfills/wallet_market_pnl.parquet' (FORMAT PARQUET, COMPRESSION ZSTD)")

print(con.sql("""
SELECT count(*) wallet_markets, count(DISTINCT wallet) wallets,
       count(DISTINCT condition_id) markets,
       round(sum(gross_usdc)/1e6,1) gross_usdc_M,
       round(sum(pnl_vs_resolution)/1e3,1) net_pnl_k
FROM wallet_market""").df().to_string(index=False))
print(con.sql("""
SELECT round(sum(gross_usdc) FILTER (ever_taker)/sum(gross_usdc),3) taker_share
FROM wallet_market""").df().to_string(index=False))
print("coverage: share of tape legs matched to a resolved token:")
print(con.sql("""
SELECT count(*) FILTER (tp.asset_id IS NOT NULL) * 1.0 / count(*) AS matched_frac
FROM legs l LEFT JOIN token_payout tp USING (asset_id)""").df().to_string(index=False))
