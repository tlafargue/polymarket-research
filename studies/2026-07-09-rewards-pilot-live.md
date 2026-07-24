# Live pilot of the rewards quiet tail: payouts verified at 0.70× model; economics falsified at min-size by the pickoff tail (2026-07-07 → 09)

**Question:** The 2026-07-04 study left ONE unverified layer: does Polymarket's
sampler actually PAY a lone min-size quoter as modeled (share, `b` multiplier,
dust-adjusted midpoint on sparse books)? And do the net economics survive
contact with live flow? (Executed from a separate private pilot repo; this repo still
never trades.)

**Answer: the payouts are real and remarkably calibrated: realized = 0.70×
modeled on two consecutive full days (0.696, 0.698), but the strategy's net
economics are falsified at min-size scale.** Seven fills from five
information-lump events over ~40h of quoting cost −$18.33 in marked inventory
against +$7.52 of realized rewards, and the day-2 rescan showed the "safely
quotable" universe is **empty**: quiet pools are quiet because their books are
ghost towns (fog mids), and tight-book markets are already competed to
single-digit shares. The gate that opened on paper closes live.

## Setup

Micro-pilot per plan: 5 markets, $190 capital (min_size × $1 each), quoting
`rewards_min_size` both sides (BUY token0 + BUY token1) at `mid ±
max_spread/2`, post-only, 60s recenter, every quote/cancel/fill/model-accrual
snapshot to parquet (8,533 event rows). Slate (2026-07-07 scan, fresh): Glean
valuation LOW $6.5B ($20/day pool), Databricks valuation HIGH $190B ($20/day),
Trump-says-"Heart Attack" ($10/day), Padres clinch ($6/day), Ken Martin DNC
($5/day; PM cut Heart Attack to $5/day at go-live). Quoting live 16:47 UTC
Jul 7 → 11:15 UTC Jul 9 (~42.5h session incl. pulls/rotation).

## Finding 1: payout calibration (the go/no-go metric): 0.70×, stable

| market (day 1) | modeled | realized | ratio |
|---|---|---|---|
| Glean | $2.283 | $1.668 | 0.73 |
| Heart Attack | $0.828 | $0.483 | 0.58 |
| Databricks | $0.441 | $0.213 | 0.48 |
| Padres | $0.241 | $0.237 | **0.98** |
| Ken Martin | $0.173 | $0.158 | **0.91** |
| **total day 1** | **$3.97** | **$2.76** | **0.696** |
| **total day 2** | **$6.48** | **$4.53** | **0.698** |

- **A lone min-size quoter IS paid.** Every market paid every day, including
  sub-$1 amounts; the **$1 minimum is not per-market** (account-level at
  worst; the overlay's per-market zeroing was too pessimistic).
- **The share formula is essentially exact on real (tight-book, competed)
  markets**: Padres 0.98/1.06 across days at 5–8% share, Ken Martin 0.91.
  The porting of `S = ((v−s)/v)²`, average-of-sides othersQ, `myQ = 0.25·ms`
  is validated.
- **The haircut concentrates on sparse books** (0.48–0.73), consistent with
  PM's sampled/dust-adjusted midpoint disagreeing with a book-derived mid
  exactly where the 07-04 study flagged it, and/or `b < 1`. Two days landing
  on 0.70 ± 0.002 in aggregate says systematic, not noise. **Use 0.70× as the
  calibration constant on any future rewards modeling.**
- Earnings accounting quirk: rewards ledger denominates in USDC.e terms with
  an `asset_rate` (~0.9997) conversion; paid to the deposit-wallet funder.

## Finding 2: the fill ledger: the tail eats the pool

7 fills, 5 distinct information events, ~40h, 5 markets:

| when (UTC) | market | fill | event signature | marked P&L at close |
|---|---|---|---|---|
| 07 17:23 | Padres | 10sh YES @0.18 | benign partial | −$0.55 |
| 07 20:13 | Databricks | 50sh NO @0.72 | sweep + 15¢ gap (0.26→0.41) | **−$11.75** |
| 08 00:12–00:43 | Ken Martin | 47.3sh YES @0.49–0.59 | post-news whipsaw on fog book (walked 0.455→0.62; closed marked at 0.45) | −$5.89 |
| 08 11:26 | Glean | 50sh NO @0.55 | sweep + 20¢ gap (0.425→0.62), later mean-reverted | −$0.50 |
| 08 21:13 | Heart Attack | 17.9sh YES @0.44 | benign partial, orderly book | +$0.36 |
| | | | **total** | **−$18.33 on $100.33** |

Against the 07-04 model's prediction (fill cost ≈ 4% of accrual, ~1 pickoff
per market-week): we took **5 events on 5 markets in <2 days**, and marked
fill losses ran ~2.4× realized rewards. Real resting size appears to attract
flow that simulated quotes do not, and the events cluster in exactly the
categories the tail is made of (single-company valuations, political-position
and mention markets; lumpy-news assets).

## Finding 3: the structural closure: there is no safe subset

Day-2 rescan (same pipeline, fresh): 140 tape-ranked candidates. Books with
external spread ≤ 10¢: **6**. Intersection with calm tape (max 14d
trade-to-trade jump ≤ 15¢): **0**. The $60/day pools (Trump-mention weeklies)
sit on 79–92¢-wide books where "mid" is fiction; quoting mid ± 2.25¢ there is
writing free options against news lumps (Findings 2). Markets with real books
are already competed (othersQ > 0 → share ≤ ~0.5 and falling; competitors
arrived on OUR slate within hours of the scan). **The premise "uncontested AND
safely quotable" is a near-empty set**, and this is structural: the pool is
unclaimed exactly where claiming it means quoting into fog.

Bot-side mitigations built and validated live (gap-pull >2×band/loop,
post-fill cooldown, wide-external-book refusal, 24h blacklists): they work
(the hardened slate's only fill was bounded at +$0.36), but under them the quotable
universe collapses to ~2–3 competed markets earning pennies/day. Safety and
yield are the same dial turned opposite ways.

## Verdict

Pilot stopped 2026-07-09 ~11:15 UTC by user decision (option C), account
verified flat of orders. **Kill rationale:** the rewards axis passed (0.70 ≥
0.50 kill-switch), but the economics axis failed structurally: not a bad
draw, a composition effect. Scaling to top-100 would scale the tail with the
pool. Residual inventory ($82 marked, held rather than crossing fog spreads to
exit) resolves or gets dispositioned manually. Realized rewards $7.52; final
net marked ≈ −$10.8 plus infra knowledge.

**What would change the verdict:** (a) sub-minute mid tracking via WS with
event-detection faster than the sweep (infrastructure heavy; still can't fix
fog mids); (b) quoting at the band edge (s→v) cuts score 4× for ~1¢ more
gap protection; arithmetic says no; (c) a payout regime change (bigger pools
on tight-book markets). None recommended. This closes the rewards family; the
0.70 calibration and the v2-era API map (pilot repo `CLAUDE.md`) are the
reusable assets.

## Infra map discovered en route (recorded in the private pilot repo's notes)

Order-version migration killed the entire legacy client stack
(`py-clob-client`/`@polymarket/clob-client` → **`py-clob-client-v2`** etc.);
new UI accounts are POLY_1271 deposit wallets (signature_type=3, funder =
beacon proxy); the server heartbeat is an echo-protocol dead-man (wrong id ⇒
rolling cancel of ALL orders); `/rewards/user*` needs `signature_type`;
regular-vs-negrisk V2 exchange labels are the reverse of what the fill-tape
inference suggested; trading endpoint is geofenced by egress IP independently
of account state.
