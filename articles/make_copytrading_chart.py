"""Decile persistence chart for the copy-trading article.

Reads the wallet-level split-half table produced by scripts/wallet_skill.py,
buckets wallets into deciles of first-half edge, and plots each decile's
mean edge in both halves. Renders article/copytrading-chart.png.

Run from anywhere:  uv run --with matplotlib,pandas,pyarrow python articles/make_copytrading_chart.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

HERE = Path(__file__).resolve().parent
TABLE = HERE.parent / "data" / "wallet_skill_splithalf.parquet"
OUT = HERE / "copytrading-chart.png"

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
BLUE = "#2a78d6"   # second half — the finding
GRAY = "#9b9a96"   # first half — context
GRID = "#e8e7e4"
AXIS = "#d8d7d3"


def main() -> None:
    df = pd.read_parquet(TABLE)
    df["dec"] = pd.qcut(df["edge_a"], 10, labels=False)
    dec = df.groupby("dec").agg(a=("edge_a", "mean"), b=("edge_b", "mean"))
    a = dec["a"] * 100
    b = dec["b"] * 100
    x = dec.index.to_numpy()

    fig, ax = plt.subplots(figsize=(6.2, 6.2), dpi=220)
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)

    w = 0.38
    ax.bar(x - w / 2, a, width=w, color=GRAY, zorder=3)
    ax.bar(x + w / 2, b, width=w, color=BLUE, zorder=3)

    ax.axhline(0, color=AXIS, linewidth=1.4, zorder=2)

    ax.annotate(f"+{a.iloc[9]:.0f}%", (9 - w / 2, a.iloc[9]), xytext=(0, 5),
                textcoords="offset points", ha="center", va="bottom",
                fontsize=12, color=INK_2, fontweight="bold")
    ax.annotate(f"{a.iloc[0]:.0f}%", (0 - w / 2, a.iloc[0]), xytext=(0, -5),
                textcoords="offset points", ha="center", va="top",
                fontsize=12, color=INK_2, fontweight="bold")
    ax.annotate(f"{b.iloc[9]:.1f}%", (9 + w / 2, b.iloc[9]), xytext=(2, -5),
                textcoords="offset points", ha="center", va="top",
                fontsize=12, color=INK, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(
        ["Biggest\nlosers", "2", "3", "4", "5", "6", "7", "8", "9", "Biggest\nwinners"],
        fontsize=10.5, color=INK,
    )
    yticks = [-40, -20, 0, 20, 40]
    ax.set_yticks(yticks)
    ax.set_yticklabels([f"{t:+d}%" if t else "0%" for t in yticks], fontsize=11, color=INK)

    ax.set_xlabel("Wallets ranked by first-half performance, in tenths",
                  fontsize=12.5, color=INK, labelpad=8)
    ax.set_ylabel("Return per dollar traded", fontsize=12.5, color=INK, labelpad=8)

    ax.grid(True, axis="y", color=GRID, linewidth=0.8, zorder=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=AXIS, labelcolor=INK, length=3)

    ax.text(0, 1.155, "Past winners don't stay winners",
            transform=ax.transAxes, fontsize=15, color=INK,
            fontweight="bold", va="bottom")
    ax.text(
        0, 1.03,
        "6,119 Polymarket wallets, June 10 – July 3, 2026, split into two halves\n"
        "Gray: return in the first half (wallets ranked by it) · Blue: the same\n"
        "wallets' return in the second half",
        transform=ax.transAxes, fontsize=10.5, color=INK_2, va="bottom",
    )

    fig.tight_layout()
    fig.savefig(OUT, facecolor=SURFACE, bbox_inches="tight")
    print(f"wrote {OUT}")
    print(pd.DataFrame({"first_half_%": a.round(1), "second_half_%": b.round(1)}).to_string())


if __name__ == "__main__":
    main()
