"""Self-contained verification: recompute the published headline statistics
from the tables in data/. No private archive needed.

Run from the repo root:  uv run --with pandas,pyarrow,scipy python reproduce/verify_stats.py
(scipy is optional — without it the Spearman p-values are skipped.)
"""

from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"

try:
    from scipy.stats import binomtest, spearmanr

    HAVE_SCIPY = True
except ImportError:
    HAVE_SCIPY = False


def spearman(a, b, label):
    if HAVE_SCIPY:
        rho, p = spearmanr(a, b)
        print(f"  {label}: Spearman rho={rho:.4f} p={p:.3f}")
    else:
        rho = pd.Series(a).corr(pd.Series(b), method="spearman")
        print(f"  {label}: Spearman rho={rho:.4f} (install scipy for p-value)")


print("== Calibration (favorite-longshot) ==")
for h in ("1hour", "6hours", "24hours"):
    df = pd.read_parquet(DATA / f"calibration_trades_{h}_10b.parquet")
    covered = ((df.mean_price >= df.wilson_lo) & (df.mean_price <= df.wilson_hi)).sum()
    print(f"  {h}: n={int(df.n.sum()):,} markets, "
          f"{covered}/10 buckets have mean price inside the 95% Wilson interval")
df = pd.read_parquet(DATA / "calibration_trades_24hours_10b.parquet")
top = df.iloc[-1]
print(f"  24h top bucket: priced {top.mean_price:.3f}, realized {top.realized_rate:.3f}")

print("== Wallet skill (split-half persistence) ==")
w = pd.read_parquet(DATA / "wallet_skill_splithalf.parquet")
print(f"  qualifying wallets: {len(w):,}")
spearman(w.edge_a, w.edge_b, "all")
spearman(*(lambda s: (s.edge_a, s.edge_b))(w[w.maker_frac < 0.3]), "taker-heavy")
w["dec"] = pd.qcut(w.edge_a, 10, labels=False)
dec = w.groupby("dec").agg(edge_a=("edge_a", "mean"), edge_b=("edge_b", "mean"))
print((dec * 100).round(1).rename(columns={"edge_a": "first_half_%", "edge_b": "second_half_%"}).to_string())
w["pnl_a"] = w.edge_a * w.ga
w["pnl_b"] = w.edge_b * w.gb
big = w[w.pnl_a > 10_000]
pos = int((big.pnl_b > 0).sum())
print(f"  wallets >$10k in period A: {len(big)}; positive in B: {pos}; "
      f"combined B P&L: ${big.pnl_b.sum():,.0f}")
if HAVE_SCIPY:
    print(f"  binomial p (vs coin flip): {binomtest(pos, len(big)).pvalue:.2f}")
