"""Rebuild the robustness figure from the saved 1966 analysis report values."""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)

data = {
    "MLB": [
        ("Main (year-month FE)", 0.038, -0.076, 0.152),
        ("Pooled-month FE", 0.039, -0.080, 0.158),
        ("Recorded-hour control", 0.033, -0.087, 0.154),
        ("No doubleheaders", 0.049, -0.058, 0.157),
    ],
    "NBA": [
        ("Main (year-month FE)", -0.070, -1.060, 0.921),
        ("Pooled-month FE", -0.064, -1.069, 0.940),
        ("Recorded-hour control", -0.042, -1.040, 0.956),
    ],
}

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 9,
    "axes.labelsize": 9,
    "axes.titlesize": 11,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.edgecolor": "#536273",
    "text.color": "#172B3F",
    "axes.labelcolor": "#172B3F",
    "xtick.color": "#536273",
    "ytick.color": "#536273",
    "pdf.fonttype": 42,
    "svg.fonttype": "none",
})

fig, axes = plt.subplots(1, 2, figsize=(10.3, 3.5), constrained_layout=True)
colors = {"MLB": "#168A83", "NBA": "#C17B28"}
limits = {"MLB": (-0.12, 0.19), "NBA": (-1.28, 1.18)}

for ax, (league, specs) in zip(axes, data.items()):
    ys = np.arange(len(specs))[::-1]
    est = np.array([x[1] for x in specs])
    lo = np.array([x[2] for x in specs])
    hi = np.array([x[3] for x in specs])
    ax.axvline(0, color="#536273", lw=1.0, ls=(0, (3, 3)), zorder=0)
    ax.errorbar(
        est, ys, xerr=np.vstack((est - lo, hi - est)), fmt="o",
        color=colors[league], ecolor=colors[league], capsize=3,
        markersize=5, linewidth=1.5, zorder=3,
    )
    ax.set_yticks(ys, [x[0] for x in specs])
    ax.set_xlim(*limits[league])
    ax.set_title(league, loc="left", fontweight="bold", color=colors[league], pad=8)
    ax.set_xlabel("Percentage points per 1,000 fans")
    ax.grid(axis="x", color="#DDE4EA", linewidth=0.7)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#AAB5BF")
    ax.tick_params(axis="y", length=0, pad=7)
    for y, value in zip(ys, est):
        ax.annotate(f"{value:+.3f}", (value, y), xytext=(6, 6),
                    textcoords="offset points", color=colors[league],
                    fontsize=8, fontweight="bold")

fig.savefig(OUT / "robustness_sensitivity.pdf", bbox_inches="tight")
fig.savefig(OUT / "robustness_sensitivity.png", dpi=240, bbox_inches="tight")
