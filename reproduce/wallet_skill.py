"""Wallet-skill stage 2: split-half persistence of wallet edge.

Period A: fills < 2026-06-22; period B: fills >= 2026-06-22 (both only on
markets that resolved by the resolutions snapshot). Edge = fee-inclusive
P&L vs resolution / gross notional. Gates: >=10 resolved markets AND
>=$500 gross in each half. Tests:
  1. Spearman rank corr of edge_A vs edge_B across qualifying wallets.
  2. Decile transition: mean edge_B by decile of edge_A (the copy question).
  3. Same split for maker-heavy (maker_frac>0.7) vs taker-heavy (<0.3).
"""
from __future__ import annotations

import duckdb
import pandas as pd
from scipy import stats

con = duckdb.connect()
con.execute("SET memory_limit='10GB'")
con.execute("SET temp_directory='data/scratch/duck_tmp'")
con.execute("SET preserve_insertion_order=false")

EXCHANGES = "('0xe2222d279d744050d28e00520010520000310f59','0xe3333700ca9d93003f00f0f71f8515005f6c00aa')"
ANCHOR_BLOCK, ANCHOR_TS = 88_229_743, "2026-06-10 00:00:00"
CUTOFF = "2026-06-22 00:00:00"

con.execute(f"""
CREATE OR REPLACE VIEW legs AS
SELECT maker AS wallet,
  CASE WHEN taker IN {EXCHANGES} THEN 'taker' ELSE 'maker' END AS role,
  CASE WHEN maker_asset_id='0' THEN taker_asset_id ELSE maker_asset_id END AS asset_id,
  CASE WHEN maker_asset_id='0' THEN 'buy' ELSE 'sell' END AS side,
  CASE WHEN maker_asset_id='0' THEN taker_filled ELSE maker_filled END/1e6 AS shares,
  CASE WHEN maker_asset_id='0' THEN maker_filled ELSE taker_filled END/1e6 AS usdc,
  fee/1e6 AS fee_usd,
  TIMESTAMP '{ANCHOR_TS}' + INTERVAL (round((block-{ANCHOR_BLOCK})*1.5)) SECOND AS ts
FROM read_parquet('data/scratch/walletfills/fills_*.parquet')
WHERE maker_asset_id='0' OR taker_asset_id='0'
""")
con.execute("""
CREATE OR REPLACE TABLE token_payout AS
WITH m AS (
  SELECT condition_id, from_json(clob_token_ids_json,'["VARCHAR"]') toks,
         from_json(outcome_prices_json,'["VARCHAR"]') prices,
         TRY_CAST(closed_time_raw AS TIMESTAMP) closed_time
  FROM 'data/backfill/markets_closed.parquet'
  WHERE closed AND clob_token_ids_json IS NOT NULL AND outcome_prices_json IS NOT NULL)
SELECT condition_id, toks[i] asset_id, TRY_CAST(prices[i] AS DOUBLE) payout, closed_time
FROM m, LATERAL generate_series(1,len(toks)) g(i)
WHERE toks[i] IS NOT NULL AND TRY_CAST(prices[i] AS DOUBLE) IN (0.0,1.0)
""")

con.execute(f"""
CREATE OR REPLACE TABLE wp AS
SELECT wallet,
  CASE WHEN ts < TIMESTAMP '{CUTOFF}' THEN 'A' ELSE 'B' END AS period,
  tp.condition_id,
  sum(CASE WHEN side='buy' THEN shares*tp.payout - usdc
           ELSE usdc - shares*tp.payout END
      - CASE WHEN role='taker' THEN fee_usd ELSE 0 END) AS pnl,
  sum(usdc) AS gross,
  sum(CASE WHEN role='maker' THEN usdc ELSE 0 END)/nullif(sum(usdc),0) AS maker_frac
FROM legs l JOIN token_payout tp USING (asset_id)
WHERE l.ts <= coalesce(tp.closed_time, TIMESTAMP '2100-01-01')
GROUP BY 1,2,3
""")

w = con.sql("""
WITH per AS (
  SELECT wallet, period, sum(pnl) pnl, sum(gross) gross,
         count(*) n_markets, avg(maker_frac) maker_frac
  FROM wp GROUP BY 1,2)
SELECT a.wallet,
       a.pnl/a.gross AS edge_a, b.pnl/b.gross AS edge_b,
       a.n_markets na, b.n_markets nb, a.gross ga, b.gross gb,
       (a.maker_frac + b.maker_frac)/2 AS maker_frac,
       a.pnl + b.pnl AS total_pnl
FROM per a JOIN per b USING (wallet)
WHERE a.period='A' AND b.period='B'
  AND a.n_markets>=10 AND b.n_markets>=10 AND a.gross>=500 AND b.gross>=500
""").df()
print(f"qualifying wallets: {len(w):,}")

def report(sub: pd.DataFrame, label: str):
    if len(sub) < 50:
        print(f"[{label}] n={len(sub)} — too few")
        return
    rho, p = stats.spearmanr(sub.edge_a, sub.edge_b)
    print(f"\n[{label}] n={len(sub):,}  Spearman(edge_A, edge_B) = {rho:.3f} (p={p:.1e})")
    sub = sub.copy()
    sub["dec"] = pd.qcut(sub.edge_a, 10, labels=False, duplicates="drop")
    t = sub.groupby("dec").agg(
        edge_a=("edge_a", "mean"), edge_b=("edge_b", "mean"),
        med_edge_b=("edge_b", "median"),
        pnl_b_total=("edge_b", lambda x: (sub.loc[x.index, "edge_b"] * sub.loc[x.index, "gb"]).sum()),
        n=("wallet", "size")).round(4)
    print(t.to_string())

report(w, "ALL")
report(w[w.maker_frac < 0.3], "TAKER-heavy (directional)")
report(w[w.maker_frac > 0.7], "MAKER-heavy")
w.to_parquet("data/scratch/walletfills/wallet_skill_splithalf.parquet", index=False)
print("\nwrote wallet_skill_splithalf.parquet")
