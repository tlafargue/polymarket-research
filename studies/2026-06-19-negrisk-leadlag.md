# Cross-market lead-lag in NegRisk baskets: first measurement (2026-06-19)

**Question (study "b"):** when one leg of a NegRisk event reprices, do sibling
legs follow with an exploitable lag (a directional micro-momentum edge)?

**Answer (mid arm): no tradable lead-lag.** Sibling legs co-move essentially
**contemporaneously** (within ~250 ms, at or below a non-colocated taker's
reaction time), the predictable component **decays to zero by 1–2 s** rather
than ramping up, and its magnitude (~0.1–0.4¢ in-play) is **10–50× below the
5¢ median spread**. The signal fails the tradability kill-switch (τ* below
reaction time) and the spread hurdle simultaneously.

## Method

Methodology: `docs/studies/negrisk-leadlag-methodology.md`. Event-response
estimator on raw leg **mids** (micro-price arm deferred): condition on lead
leg A's sustained mid move ≥ θ=2¢ at t0 (σ = sign), measure laggard B's
σ-signed mid change forward `fR(τ)=σ·(mid_B(t0+τ)−mid_B(t0⁻))` and backward
`bR(τ)` over τ ∈ {0.1…30 s}. A real, tradable lead-lag shows `fR(τ)` **ramping
up** at τ > 0 (small at 0.1 s, peaking at the lag), `bR` flat, placebos ~0.

- Census basis: 361 fully-quoted n≥3 NegRisk events, 2026-06-15→17 (post-fix),
  5.29 M BBO rows. Liquid pairs only (top-3 legs by quote count).
- Regime split: in-play **burst** (≥10 leg-A quotes within ±5 s of the
  trigger) vs **quiet**.
- Negative controls run alongside: **time-shuffle** (NC1) and **cross-event
  placebo** (NC2), on the identical pipeline.

## Result (signed mid response, cents; liquid leg → less-liquid)

In-play burst regime:

| τ (s) | real fwd | real bwd | shuffle | cross-event |
|---|---:|---:|---:|---:|
| 0.10 | 0.133 | 0.104 | 0.009 | −0.001 |
| 0.25 | 0.140 | 0.085 | 0.008 | −0.000 |
| 0.50 | 0.068 | 0.051 | −0.009 | 0.010 |
| 1.00 | 0.013 | 0.024 | −0.000 | 0.011 |
| 2.00 | −0.002 | 0.008 | −0.010 | −0.008 |
| 5.00 | 0.007 | 0.013 | −0.012 | 0.001 |
| 30.0 | −0.024 | −0.014 | −0.008 | −0.031 |

Quiet regime: same shape at ~1/10 the magnitude (peak ~0.03¢).

Readout: the response is **front-loaded and decaying**, not ramping; the
co-movement is essentially contemporaneous (≤250 ms) and then mean-reverts.
`fwd ≈ bwd` (directional asymmetry ~0.03¢). The placebos confirm the ~0.13¢
co-move is *real but mechanical* (shuffle/cross-event ~0), not exploitable
information flow. In-play is more active than quiet but **faster, not
laggier**: the opposite of a tradable edge.

The naive all-pairs pool (first cut) showed ~0.02¢ flat because the sticky
near-zero longshot legs dilute the liquid-pair co-movement; restricting to the
liquid top-3 raises it to ~0.13¢ but the *shape* (contemporaneous, decaying)
and the spread gap are unchanged.

## Why the expensive machinery is not warranted

The methodology gates the micro-price arm, Hayashi-Yoshida confirmation, and
the tradability backtest behind a measurement that clears two bars. Both fail
here by a wide margin:
- **Kill-switch (τ* ≥ reaction time):** the response peaks at τ ≤ 0.25 s and is
  gone by 2 s. There is no lag to act on; a non-colocated taker (≥250 ms)
  arrives after the co-move is over.
- **Spread hurdle:** even the contemporaneous co-move (~0.13¢) is 1–2 orders
  below the 5¢ median spread you must cross twice.
Micro-price (bounce-robust) and HY can only *shrink* an already-sub-cent,
sub-reaction-time signal. The verdict stands without them.

## Caveats

- Mid arm only; crude burst proxy; no formal event-block bootstrap CI (the
  magnitude/shape gap to tradability is too large for inference to change the
  verdict). A genuinely *informational* sub-250 ms lead-lag may well exist;
  it is a fact about price discovery, an explicit **non-finding about profit**
  for anyone slower than colocated.
- 3 post-fix days; clean-resolving liquid cohort (survivorship toward fast
  price discovery, i.e. toward *less* lead-lag).
- Reproduce: `scripts/leadlag_refined.py` over the existing
  `negrisk_bbo` silver.
