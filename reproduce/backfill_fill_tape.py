"""Backfill the Polymarket on-chain fill tape (OrderFilled) from Polygon.

Regular-markets exchanges only by default (excludes the 5-min crypto
exchange 0xe11118..., ~78% of fills, negligible skill signal):
  0xe2222d279d744050d28e00520010520000310f59  (regular markets)
  0xe3333700ca9d93003f00f0f71f8515005f6c00aa  (combos)

Topic0 = 0xd543adfd945773f1a62f74f0ee55a5e3b9b1a28262980ba90b1a89f2ea84d8ee
  topics: [sig, orderHash, maker, taker]; data: 7x uint256
  [makerAssetId, takerAssetId, makerFilled, takerFilled, fee, 0, 0]

RPC: polygon.gateway.tenderly.co (only free endpoint that serves real
ranges — verified 2000-block getLogs fine). Chunked + resume: one parquet
per 20k-block span under data/scratch/walletfills/; a span's file is
written atomically (tmp+rename) so partial runs resume cleanly.

Usage: backfill_fill_tape.py [start_block] [end_block]
Defaults: 88229743 (2026-06-10 00:00 UTC) -> latest.
"""
from __future__ import annotations

import pathlib
import sys
import time

import httpx
import pandas as pd

RPC = "https://polygon.gateway.tenderly.co"
TOPIC = "0xd543adfd945773f1a62f74f0ee55a5e3b9b1a28262980ba90b1a89f2ea84d8ee"
EXCHANGES = [
    "0xe2222d279d744050d28e00520010520000310f59",
    "0xe3333700ca9d93003f00f0f71f8515005f6c00aa",
]
OUT = pathlib.Path("data/scratch/walletfills")
OUT.mkdir(parents=True, exist_ok=True)
CHUNK = 2_000       # blocks per getLogs call
SPAN = 20_000       # blocks per parquet file (10 calls)

client = httpx.Client(timeout=90)


def rpc(method: str, params: list, tries: int = 6):
    for a in range(tries):
        try:
            r = client.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            r.raise_for_status()
            j = r.json()
            if "error" in j:
                raise RuntimeError(j["error"])
            return j["result"]
        except Exception:
            if a == tries - 1:
                raise
            time.sleep(min(2 ** a, 30))


def get_logs(frm: int, to: int) -> list[dict]:
    return rpc("eth_getLogs", [{
        "fromBlock": hex(frm), "toBlock": hex(to),
        "address": EXCHANGES, "topics": [TOPIC],
    }])


def decode(lg: dict) -> dict:
    d = lg["data"][2:]
    w = [d[i * 64:(i + 1) * 64] for i in range(len(d) // 64)]
    return {
        "block": int(lg["blockNumber"], 16),
        "log_index": int(lg["logIndex"], 16),
        "tx_hash": lg["transactionHash"],
        "exchange": lg["address"].lower(),
        "order_hash": lg["topics"][1],
        "maker": "0x" + lg["topics"][2][-40:],
        "taker": "0x" + lg["topics"][3][-40:],
        "maker_asset_id": str(int(w[0], 16)),
        "taker_asset_id": str(int(w[1], 16)),
        "maker_filled": int(w[2], 16),
        "taker_filled": int(w[3], 16),
        "fee": int(w[4], 16),
    }


start = int(sys.argv[1]) if len(sys.argv) > 1 else 88_229_743
end = int(sys.argv[2]) if len(sys.argv) > 2 else int(rpc("eth_blockNumber", []), 16)
print(f"backfilling blocks {start:,} -> {end:,} ({(end-start)/57600:.1f} days)", flush=True)

t0 = time.time()
total = 0
spans = list(range(start, end, SPAN))
for si, s0 in enumerate(spans):
    s1 = min(s0 + SPAN, end)
    fp = OUT / f"fills_{s0}_{s1}.parquet"
    if fp.exists():
        continue
    rows = []
    for c0 in range(s0, s1, CHUNK):
        rows += [decode(x) for x in get_logs(c0, min(c0 + CHUNK, s1) - 1)]
    tmp = fp.with_suffix(".tmp")
    pd.DataFrame(rows).to_parquet(tmp, index=False)
    tmp.rename(fp)
    total += len(rows)
    if si % 5 == 0:
        el = time.time() - t0
        done_spans = si + 1
        print(f"  span {si+1}/{len(spans)} ({s1:,}): +{len(rows):,} logs "
              f"(run total {total:,}, {el/60:.0f}m elapsed)", flush=True)

print(f"DONE: {total:,} new logs -> {OUT} ({(time.time()-t0)/60:.0f} min)")
