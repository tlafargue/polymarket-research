# Polymarket edge research, March–July 2026

Over four months I tested roughly sixteen hypothesized trading edges on
Polymarket, the things people assure each other are free money, against a
full-universe capture of the order book: a multi-terabyte tick archive,
collected because historical quotes cannot be backfilled from any public
API. The method was cheapest-decisive-falsification-first: find
the fastest honest test that could kill an idea, run it, write up the result
either way. Almost everything died. This repo is the public record: the
study writeups, the small output tables behind them, the published articles,
and enough code to verify the headline numbers yourself.

The one-line summary of the whole program: **the liquid book is efficient to
within its adversely-selected spread**. The apparent edges were spread,
survivorship, look-ahead, stale quotes, or adverse selection wearing a
costume. The single strategy that opened on paper (farming uncontested
liquidity-rewards pools) was live-piloted with real money and closed: the
payouts were real, at a remarkably stable 0.70× of model, and the economics
still didn't survive.

## Layout

- `studies/`: the study writeups, plus `FINDINGS.md`, the one-page ledger.
- `articles/`: the two public articles (calibration, copy-trading) with
  their charts and chart scripts.
- `data/`: the small final output tables the articles' verification blocks
  cite (see `data/README.md` for schemas). Raw captures are permanently out
  of scope.
- `reproduce/`: study code and `verify_stats.py`, which recomputes every
  published headline number from `data/` alone. `reproduce/README.md` states
  exactly what runs self-contained and what needs the private archive.

## The studies

| study | one-line finding |
|---|---|
| [Favorite-longshot calibration](studies/2026-06-10-calibration-pilot.md) | Null: prices sit on the diagonal; no exploitable miscalibration at 1h–24h horizons ($10k–$1M band, Mar–Jun 2026) |
| [NegRisk sum-to-one arb](studies/2026-06-19-negrisk-sum-to-one.md) | Null: apparent 78¢ basket gaps are stale-quote artifacts; a ≤2s freshness gate leaves zero |
| [NegRisk cross-market lead-lag](studies/2026-06-19-negrisk-leadlag.md) | Null: sibling legs co-move within ~250 ms; predictable component ~0.1–0.4¢ vs 5¢ spreads |
| [Market-making kill-shot](studies/2026-06-22-market-making-killshot.md) | Dead: queue-aware fills flip a naive +0.29¢/share to −0.33¢/share; fills are ~9× more toxic than average |
| [Soccer cross-venue](studies/2026-06-25-soccer-forecasting-crossvenue.md) | Null: Polymarket pre-match 1X2 matches the sharp closing line (median gap 0.7¢); no forecast or arb edge |
| [In-play divergence pilot](studies/2026-06-27-inplay-divergence-pilot.md) | Null: PM tracks the sharp line to ~0.9% in-play; only a faint, untradable hint the book leads |
| [Wallet skill / copy-trading](studies/2026-07-03-wallet-skill-splithalf.md) | Dead: past wallet edge has zero rank correlation with future edge (6,119 wallets); the only repeaters are uncopyable market makers |
| [Event latency on macro prints](studies/2026-07-04-event-latency.md) | Mechanism, no trade: macro-subject markets reprice in 3–98 s over 40–60¢, but the window holds no size |
| [Rewards quiet tail (paper)](studies/2026-07-04-rewards-quiet-tail.md) | Opened: ~$10–13k/day of uncontested reward pools (the whole qualifying tail) at modeled sole-quoter share; modeled net capture on the top-100 selection ≈ $5.8k/day |
| [Rewards quiet tail (live pilot)](studies/2026-07-09-rewards-pilot-live.md) | Closed: payouts real at 0.70× model; pickoff tail ran ~2.4× rewards; the "safe" universe is empty |

Supporting methodology specs: [NegRisk sum-to-one](studies/negrisk-methodology.md),
[NegRisk lead-lag](studies/negrisk-leadlag-methodology.md). Three early probes
(thin-market calibration, resolution-convergence, new-listing drift) are
summarized in the [ledger](studies/FINDINGS.md) table; their writeup lived in
an internal memo not included here.

## Articles

- [A 90% Chance on Polymarket Means 90%. I Checked 6,000 Markets.](articles/calibration-article.md)
- [The Smart Wallets Weren't Smart. I Checked 6,119 of Them.](articles/copytrading-article.md)

Every number in both articles traces to a file in this repo; each article
ends with a claim-by-claim verification block.

## License

Dual: prose (writeups, articles, READMEs) under CC BY 4.0, code under MIT.
See [LICENSE.md](LICENSE.md).
