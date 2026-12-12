"""Build the unbranded paper figures from checked summaries, not raw archives."""

import csv
import json
import os
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("MPL_IGNORE_SYSTEM_FONTS", "1")
os.environ.setdefault("SOURCE_DATE_EPOCH", "1797033600")
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedFormatter, FixedLocator

mpl.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 8.2,
        "axes.titlesize": 9.1,
        "axes.titleweight": "bold",
        "axes.titlepad": 7,
        "axes.spines.right": False,
        "axes.spines.top": False,
        "axes.linewidth": 0.65,
        "axes.edgecolor": "#637481",
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.7,
        "ytick.major.size": 2.7,
        "axes.labelcolor": "#203648",
        "text.color": "#1b3344",
        "xtick.color": "#354958",
        "ytick.color": "#354958",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "legend.fontsize": 7.5,
    }
)
BLUE = "#08658a"
ORANGE = "#af4a1f"
INK = "#142938"
FAINT = "#d9e1e5"
SEA = "#087565"


def obj(name):
    return json.loads(Path(name).read_text())


def store(fig, stem):
    fig.savefig(Path("paper") / (stem + ".pdf"), metadata={"Creator": "Matplotlib"})
    plt.close(fig)


def reversal():
    n = obj("results/limits/limits.json")["models"]
    u = obj("cards/witness.json")["models"]
    ref4 = next(
        r["reference_ua"]
        for r in obj("data/nist/etest_scores.json")
        if r["id"] == obj("results/limits/limits.json")["id"]
    )
    ref77 = obj("cards/witness.json")["revealed"]["370"][-1]
    d4 = [0.10, 0.2, 0.6, 1.4, 1.8]
    d77 = [0.01, 0.37, 0.74, 1.11, 1.48, 1.85]
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 2.64))
    fig.subplots_adjust(left=0.105, bottom=0.305, right=0.978, top=0.885, wspace=0.34)
    for ax, models, pair, x, span, ymax, mid, reference, title in (
        (
            axes[0],
            n,
            ("late4", "early4"),
            d4,
            (0.05, 0.65),
            260,
            0.2,
            ref4,
            "a    4 K     ETest 8392 / 11 / 12",
        ),
        (
            axes[1],
            u,
            ("weak", "strong"),
            d77,
            (-0.02, 0.77),
            1175,
            0.37,
            ref77,
            "b    77 K    Record U01",
        ),
    ):
        ax.set_title(title, loc="left")
        ax.set_axisbelow(True)
        ax.grid(axis="y", color=FAINT, lw=0.5)
        ax.axvline(mid, color="#b4c0c7", ls=":", lw=0.95)
        ax.axhline(100, color="#73828d", ls=(0, (3, 2)), lw=1.0)
        for name, col, ls in zip(pair, [ORANGE, BLUE], ["-", "--"], strict=True):
            ax.plot(x, models[name]["grid"][2], color=col, ls=ls, lw=1.65)
            ax.plot(mid, models[name]["grid"][2][1], marker="o", markersize=3.6, color=col)
        ax.plot(
            [x[k] for k in ([0] if ax == axes[0] else [0, 2])],
            [models[pair[0]]["grid"][2][k] for k in ([0] if ax == axes[0] else [0, 2])],
            linestyle="none",
            marker="o",
            mec=INK,
            mew=1,
            mfc="white",
            ms=5.6,
        )
        ax.plot(mid, reference, marker="D", ms=4.1, color=INK, zorder=5)
        ax.set(xlim=span, ylim=(0, ymax), xlabel="Drain magnitude (V)")
        if ax == axes[0]:
            ax.set_ylabel("Drain current (µA)")
            ax.set_xticks([0.1, 0.2, 0.3, 0.4, 0.5, 0.6])
            ax.set_yticks([0, 50, 100, 150, 200, 250])
            ax.text(0.63, 72, "100 µA", fontsize=7.3, ha="right")
        else:
            ax.set_xticks([0.01, 0.2, 0.37, 0.55, 0.74])
            ax.set_yticks([0, 250, 500, 750, 1000])
            ax.text(0.75, 133, "100 µA", fontsize=7.3, ha="right")
    handles = [
        Line2D([], [], color=ORANGE, lw=1.6, label="Late rise"),
        Line2D([], [], color=BLUE, lw=1.6, ls="--", label="Early rise"),
        Line2D([], [], color=INK, ls="none", marker="o", mfc="white", ms=5, label="Acquired knot"),
        Line2D([], [], color=INK, ls="none", marker="D", ms=4, label="Held-out reading"),
    ]
    fig.legend(
        handles=handles,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.012),
        frameon=False,
        ncol=4,
        handlelength=2,
        columnspacing=1.5,
    )
    store(fig, "crossings")


def ambiguity():
    records = [
        r for r in obj("results/nist/mpw/replays.json") if r["method"] == "dense" and r["refused"]
    ]
    records.sort(key=lambda r: r["reference_ua"])
    fig, (a, b) = plt.subplots(1, 2, figsize=(6.4, 2.62), gridspec_kw={"width_ratios": [1.12, 1]})
    fig.subplots_adjust(left=0.098, right=0.969, top=0.875, bottom=0.235, wspace=0.34)
    a.set_title("a    MPW-5 after both sweeps", loc="left")
    for i, r in enumerate(records):
        a.vlines(i + 1, max(1, r["lo"]), r["hi"], lw=1.5, color="#b9cfd9", zorder=1)
        a.scatter(i + 1, r["reference_ua"], s=7.5, c=INK, zorder=3, linewidth=0)
    a.set_yscale("log")
    a.yaxis.set_major_locator(FixedLocator([1, 10, 100, 1000]))
    a.yaxis.set_major_formatter(FixedFormatter(["1", "10", "100", "1,000"]))
    a.minorticks_off()
    a.axhline(100, color=ORANGE, lw=1.0, ls="--", zorder=2)
    a.set(
        xlim=(0, len(records) + 1),
        ylim=(0.85, 2600),
        xticks=[1, 16, 32, 48, 63],
        xlabel="Record rank by reference capacity",
        ylabel="Capacity (µA)",
    )
    a.plot([3.5], [1430], "o", color=INK, ms=3)
    a.text(6.5, 1430, "Sealed reference", color=INK, va="center", fontsize=7.1)
    a.vlines(3.5, 430, 840, lw=2.5, color="#9ebbc9")
    a.text(6.5, 610, "Feasible interval", color=BLUE, va="center", fontsize=7.1)
    b.set_title("b    77 K decisions by budget", loc="left")
    with Path("results/uta/budgets.csv").open() as f:
        rows = list(csv.DictReader(f))
    b.set_axisbelow(True)
    b.grid(axis="y", color=FAINT, lw=0.55)
    for method, label, col, ls, mark in (
        ("uncertainty", "Uncertainty", "#6e7a82", ":", "^"),
        ("grid", "Endpoints", ORANGE, "--", "s"),
        ("direct", "Direct", SEA, "-.", "v"),
        ("decision", "Decision", BLUE, "-", "o"),
    ):
        z = [r for r in rows if r["method"] == method]
        b.plot(
            [int(r["budget"]) for r in z],
            [int(r["decided"]) for r in z],
            lw=1.25,
            color=col,
            ls=ls,
            marker=mark,
            ms=3.8,
            markerfacecolor="white",
            label=label,
        )
    b.set(
        xlim=(0.8, 6.2),
        ylim=(-0.4, 22),
        xticks=range(1, 7),
        yticks=[0, 5, 10, 15, 20],
        xlabel="Maximum transfer sweeps",
        ylabel="Decisions out of 22",
    )
    b.legend(frameon=False, loc="lower right", fontsize=7.2, handlelength=2)
    store(fig, "ambiguity")


if __name__ == "__main__":
    reversal()
    ambiguity()
