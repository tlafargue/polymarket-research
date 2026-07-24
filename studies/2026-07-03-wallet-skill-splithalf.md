# Wallet skill & copy-trading viability: split-half persistence (2026-07-03)

**Question:** Polymarket settles on-chain, so every wallet's fills and P&L are
reconstructible. Is there persistent wallet skill, and can following skilled
wallets (copy-trading / informed-flow detection) survive as a strategy?

**Answer: no persistent skill in the copyable population; copy-trading is
dead.** Across 6,119 wallets active enough to score in both halves of the
window, past edge has **zero correlation with future edge** (Spearman 0.011,
p=0.39), and the *best* past-performance decile scores **worse than the median**
out of sample. The only persistent winners are a handful of professional
market-making operations whose edge (queue position, inventory management,
speed) cannot be copied by following their trades.

## Data & method

- **Fill tape:** all 31.36M `OrderFilled` events, 2026-06-10 → 07-03, from the
  NegRisk + combo exchanges (`0xe2222d…`, `0xe33337…`). *Label correction
  2026-07-08:* `0xe11118…` (excluded, 78% of platform fills) is the REGULAR
  binary exchange; it carries the 5-min crypto flow but also all standalone
  binaries, so this study's universe is negrisk+combo markets specifically,
  backfilled from Polygon (`scripts/backfill_fill_tape.py`, ~58 min via the
  tenderly public gateway). Each event is one order-owner's leg: wallet, side,
  role (maker/taker), shares, USDC, fee. 24.2M usable legs, 403,729 wallets.
- **Ground truth:** resolution payouts from `markets_closed.parquet` (2.96M
  resolved tokens). 59% of legs match a resolved token; 3.69M wallet-market
  positions, $1.65B matched notional. Sanity: aggregate wallet P&L ≈ 0
  (+0.16% of notional).
- **Split-half test:** period A = fills before 06-22, period B = after.
  Edge = fee-inclusive P&L-vs-resolution / gross notional. Qualifying: ≥10
  resolved markets AND ≥$500 gross in *each* half (n=6,119).

## Results

**Rank persistence (the decisive number):**

| population | n | Spearman(edge_A, edge_B) | p |
|---|---|---|---|
| all qualifying | 6,119 | **0.011** | 0.39 |
| taker-heavy (maker_frac<0.3: the copyable, directional traders) | 4,155 | **0.009** | 0.58 |
| maker-heavy (maker_frac>0.7) | 1,059 | 0.049 | 0.11 |

**Decile transition (all):** decile 9 of period-A edge (mean +47%!) scores
**−4.7%** in period B, *below* the middle deciles (≈−0.5%); decile 0 (−40%)
scores −4.6%. Extreme past edges are pure selection-on-noise: variance-loving
gamblers who got lucky (or unlucky) once and revert to paying spread+fees.
Taker-heavy is even cleaner: top decile −6.6% out of sample.

**Dollar-weighted (do the big sharps repeat?):** 160 wallets made >$10k in
period A. In period B they were a **coin flip**, 75/160 positive (binomial
p=0.48), and collectively **lost $95k**. The exceptions are real but
uncopyable: the top repeaters (e.g. #1: +$2.97M → +$1.89M at 16%→19% of
turnover; several others consistently positive) are **maker_frac 0.7–1.0
high-frequency market makers**. Consistent with the MM kill-shot: naive
making loses to adverse selection, but professional operations with speed and
models are profitable. Their edge is *how they quote*, not *what they hold*;
following their fills gives you their inventory without their exits, queue
priority, or hedging.

## Verdict & caveats

Fourteenth project probe, thirteenth null-for-us: **no exploitable
copy-trading / wallet-skill signal.** Whale-tracking dashboards are selling
selection bias. The positive finding: the fill tape + resolution join is now a
reusable asset (`scripts/wallet_positions.py`), and the existence of a few
persistently profitable pro MMs is direct evidence that *that* game is won on
infrastructure, not information.

- Window is 23 days (12/11 split) dominated by quick-resolving markets
  (sports/crypto dailies); a monthly-horizon skill wouldn't show. A longer
  tape (the backfill extends trivially) could revisit; the copy-trading
  premise needed week-scale persistence and doesn't have it.
- P&L excludes liquidity-rewards/rebate income (understates maker profits;
  strengthens, not weakens, the "pros win via making" read).
- Mint/merge pairs enter as paired buy legs; aggregate-zero sanity holds.
- Not tested here: *event-time* informed flow (whether some wallets' entries
  systematically precede news by minutes). That is an archive-join study on
  tick timestamps, distinct from resolution-P&L skill; it remains open and
  feeds the PM-leads-macro thread.

## Reproduce

`scripts/backfill_fill_tape.py` (tape) → `scripts/wallet_positions.py`
(stage 1: legs + P&L) → `scripts/wallet_skill.py` (stage 2: split-half).
Artifacts: `data/scratch/walletfills/{fills_*.parquet, wallet_market_pnl.parquet,
wallet_skill_splithalf.parquet}`.
