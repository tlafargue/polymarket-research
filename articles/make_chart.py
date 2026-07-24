"""Calibration chart for the favorite-longshot article.

Reads the combined-cohort 24h bucket table produced by
`pmr.studies.calibration` and renders article/calibration-chart.png.

Run from anywhere:  uv run --with matplotlib,pandas,pyarrow python articles/make_chart.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

HERE = Path(__file__).resolve().parent
TABLE = HERE.parent / "data" / "calibration_trades_24hours_10b.parquet"
OUT = HERE / "calibration-chart.png"

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
SERIES = "#2a78d6"
GRID = "#e8e7e4"
AXIS = "#d8d7d3"
DIAGONAL = "#b9b8b3"


def main() -> None:
    df = pd.read_parquet(TABLE).sort_values("bucket")
    n_total = int(df["n"].sum())

    fig, ax = plt.subplots(figsize=(6.0, 6.5), dpi=220)
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)

    ax.plot([0, 1], [0, 1], linestyle=(0, (5, 4)), color=DIAGONAL, linewidth=1.4, zorder=1)
    ax.text(
        0.215, 0.19, "perfect calibration",
        rotation=45, rotation_mode="anchor",
        ha="center", va="top", color=INK_2, fontsize=10.5,
    )

    yerr = [
        df["realized_rate"] - df["wilson_lo"],
        df["wilson_hi"] - df["realized_rate"],
    ]
    ax.errorbar(
        df["mean_price"], df["realized_rate"], yerr=yerr,
        fmt="o", color=SERIES, ecolor=SERIES,
        markersize=7.5, elinewidth=1.6, capsize=2.5, capthick=1.6,
        zorder=3,
    )

    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.02)
    ax.set_aspect("equal")
    ticks = [0, 0.25, 0.5, 0.75, 1.0]
    ax.set_xticks(ticks)
    ax.set_yticks(ticks)
    ax.set_xticklabels([f"{t:.0%}" for t in ticks], fontsize=11, color=INK)
    ax.set_yticklabels([f"{t:.0%}" for t in ticks], fontsize=11, color=INK)

    ax.set_xlabel("Market price 24h before resolution", fontsize=12.5, color=INK, labelpad=8)
    ax.set_ylabel("How often it actually happened", fontsize=12.5, color=INK, labelpad=8)

    ax.grid(True, color=GRID, linewidth=0.8, zorder=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=AXIS, labelcolor=INK, length=3)

    ax.text(
        0, 1.135, "Polymarket prices vs. what actually happened",
        transform=ax.transAxes, fontsize=14.5, color=INK,
        fontweight="bold", va="bottom",
    )
    ax.text(
        0, 1.03,
        f"{n_total:,} markets · \\$10k–\\$1M volume · resolved Mar–Jun 2026\n"
        "Dots are 10 price buckets; bars are 95% confidence ranges",
        transform=ax.transAxes, fontsize=10.5, color=INK_2, va="bottom",
    )

    fig.tight_layout()
    fig.savefig(OUT, facecolor=SURFACE, bbox_inches="tight")
    print(f"wrote {OUT} (n={n_total})")


if __name__ == "__main__":
    main()
