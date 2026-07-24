# Market-making kill-shot: adverse-fill selection (2026-06-22)

**Question:** the edge scout found a passive touch-maker nets **+0.29¢/share**
(size-weighted, 60 s), but assumed it fills on *every* trade. Does the edge
survive a realistic, queue-aware fill model, where a maker only fills when a
taker's order actually reaches its place in the queue?

**Answer: no; in the books where a maker would actually fill, the realistic
edge is negative.** A back-of-queue maker in tight books (≤2¢ spread, 84% of
trades) nets **−0.33¢/share**; the trades that fill it are **~9× more toxic**
than the trade-average. The +0.29¢ was a front-of-queue illusion plus a
wide-book mix artifact.

## Method

One hour, 2026-06-17 h18, deep collector stream: 137k trades across 5,093 assets
(the scout's `mm.parquet`: per-trade captured half-spread `hs_c` and adverse
selection `adv60` = signed mid move 60 s post-trade), joined to `book` L2 queue
depth pulled for the same hour (`mm_depth_pull.py`, fixed bid/ask parser):
`q` = displayed size at the touch on the side the maker rests (taker buy →
maker on ask → `ask_q`; taker sell → `bid_q`).

Maker net PnL/share per trade = `hs_c − adv60`. A 1-unit maker joining the back
of a queue of size `q` fills:
- **front-of-queue** (optimistic, ≈ scout): on every touch trade (`w=1`);
- **back-of-queue** (realistic): only when the trade clears the queue
  (`w = 1[size > q]`), i.e. on sweeps;
- **pro-rata**: a size-proportional slice (`w = min(1, size/(q+1))`).

Net is fill-weighted: `Σ w·net / Σ w`.

## Result (cents/share, positive = maker profits)

| segment | front-Q | **back-Q** | pro-rata | back-Q fill rate | adv on fills | adv (avg) | n |
|---|---:|---:|---:|---:|---:|---:|---:|
| ALL | +0.51 | +0.46 | +0.38 | 0.12 | 1.06 | 0.09 | 136,615 |
| **tight ≤2¢ (84%)** | +0.17 | **−0.33** | −0.30 | 0.10 | 0.80 | 0.09 | 114,632 |
| very tight ≤1¢ | +0.14 | **−0.43** | −0.36 | 0.09 | 0.78 | 0.07 | 97,977 |
| wide >5¢ (6%) | +4.83 | +4.71 | +4.88 | 0.28 | 2.11 | 0.03 | 8,155 |

Queue vs trade size: median queue 256 shares, median trade 12 shares, only
**12.4%** of trades clear the queue.

## Why the edge dies (corrected after verification)

In tight books the touch is **deep (median 362–448 shares)** while trades are
**small (median 12)**, so a back-of-queue maker fills on only ~10–12% of
trades, and the half-spread it captures (~0.5–0.9¢) does not cover the adverse
selection on those fills → **negative**.

**Correction to the mechanism (adversarial verification caught this).** My
first draft said "you fill only on large sweeps, which are ~9× more adverse."
That is **false**: adverse selection is **non-monotonic** in how far a trade
over-clears the queue. The toxicity lives in the *small* over-clears
(`size − q ∈ (0,100]`: adv60 ≈ 1.16¢); the *big* sweeps (`> 1000`) are the
**cleanest** (adv60 ≈ 0.10¢). So a small back-of-queue maker is negative
because the modest over-clears that fill it are the toxic ones, not because
"sweeps are toxic."

That non-monotonicity opens one apparent escape that the verification then
closed: a **large-quote maker (M ≈ 1000) that absorbs the clean big sweeps**
*does* flip captured-half-spread-minus-60 s-adverse positive (+0.24¢ h18,
+0.93¢ h20). But this is **directional sweep-absorption, not market-making**;
it fills one-sided (sold 3.3–5.4× more than bought; 0.8–1.0 M shares carried),
and the ~$4–10k/hr "edge" is swamped **1–13×** by the adverse mark on the
inventory the half-spread framing ignores (a 1¢ mark = $8–10k; 5¢ = $40–48k).
**The simple half-spread-vs-60 s-adverse lens is incomplete: inventory carry
is the second, decisive cost**, and it kills the only positive realistic
configuration.

## Verification (replicated + stress-tested, 2026-06-22)

A four-angle adversarial pass re-ran every load-bearing query independently:

- **Replication**: rebuilt the whole pipeline on two *fresh* hours+days
  (2026-06-16 h12, 2026-06-18 h20). Tight-book (≤2¢, ~79% of trades)
  back-of-queue stays **negative every time: −1.34¢ (h12), −0.25¢ (h20),
  −0.33¢ (h18)**; pro-rata negative in all three; front-of-queue (the
  optimistic ceiling) is barely positive or negative. ~11.5% of trades clear
  the queue in all three. Robust across hours and days.
- **Rescue**: an exhaustive sweep of smarter quoting (thin-queue, spread-band,
  queue-imbalance, order-flow filters, shorter horizon, and combinations) found
  **no rule that is net-positive at scale in tight books**; the best
  ≥1500-fill tight-book configuration was still −0.05¢. Every positive is
  wide-book leakage or collapses to ~3–6% of volume.
- **Wide-book economics**: the +4.7¢ is a **mirage**: you can't flatten at the
  60 s mid (opposite-side exit queue median 34 shares, costs the wide spread
  back), so you're **forced to carry into a 0/1 settlement a median ~3 hours
  away** (96.7% within 24 h; these are markets about to resolve). Under the
  realizable forced hold the edge collapses to +2.98¢ mean with **42.8¢ std,
  57.7% of fills losing money**. Not harvestable spread.

Residual limits: three hours across two days (not a multi-week panel); 60 s
adverse horizon; the inventory cost is estimated via a mark, not a full
inventory-aware backtest. None of these threaten the sign of the result.

## Verdict

Passive touch market-making, the one edge our seven probes left standing, is
**not profitable where it would scale.** Combined with the six prior
dead/wrong-sign probes, the evidence closes the book: no taker, arb, or maker
edge of consequence in the data examined. Polymarket's liquid book is efficient
to within its (adversely-selected) spread.
