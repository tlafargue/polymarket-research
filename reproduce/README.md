# Reproducing the published studies

Honest split: what runs against the tables shipped in `data/`, and what
needs the private raw archive (which is not, and will not be, published).

## Runs self-contained against `data/`

```bash
# Recompute every headline statistic in the two articles from the shipped tables
uv run --with pandas,pyarrow,scipy python reproduce/verify_stats.py

# Regenerate the article charts
uv run --with matplotlib,pandas,pyarrow python articles/make_chart.py
uv run --with matplotlib,pandas,pyarrow python articles/make_copytrading_chart.py
```

`verify_stats.py` reproduces, from `data/` alone: the calibration bucket
coverage at all three horizons, the 24h top-bucket numbers, the wallet-skill
Spearman correlations (all and taker-heavy), the decile transition table, and
the >$10k-cohort coin-flip result.

## Requires the private archive (documented, not runnable here)

The full pipelines are included as reference code because the methodology
lives in them, but their raw inputs are private (multi-GB backfills of the
data-api trade tape, Gamma resolutions, and the on-chain fill tape):

- **Calibration**: `reproduce/calibration.py` (the study module, with the
  private config loader replaced by a `PMR_LOCAL_DATA_ROOT` env var). The
  documented invocation was:
  `uv run python -m pmr.studies.calibration --horizon "24 hours" --buckets 10`
  Needs `backfill/data_api_trades/` (~12M trades) and
  `backfill/resolutions.parquet`. Its outputs for 1h/6h/24h at 10 buckets are
  shipped in `data/`.
- **Wallet skill**: three stages, as named in the article:
  1. `reproduce/backfill_fill_tape.py`: rebuilds the on-chain OrderFilled
     tape from a public Polygon RPC (runs anywhere, but takes ~an hour and
     ~3.8 GB; start/end blocks documented in the file).
  2. `reproduce/wallet_positions.py`: legs + P&L vs resolution. Needs the
     fill tape plus the private `backfill/markets_closed.parquet` snapshot.
  3. `reproduce/wallet_skill.py`: the split-half test. Same inputs; its
     final per-wallet output is shipped as `data/wallet_skill_splithalf.parquet`.

The NegRisk sum-to-one detector outputs are also shipped
(`data/negrisk_*.parquet`); the detector itself reads the private tick
archive and is not included.
