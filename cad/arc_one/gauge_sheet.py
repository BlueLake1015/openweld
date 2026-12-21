"""Generate the OW-G01 review sheet from the coupon parameters."""

# SPDX-License-Identifier: Apache-2.0
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle

from openweld.tracking.head_gauge import DEPTH, HALF_WIDTH, HOLD_OUT, STATIONS, root_y

INK = "#122f40"
TEAL = "#00786e"
ORANGE = "#b44a10"
PALE = "#e3eeef"
GREY = "#476378"


def label(ax, x, y, t, color=INK, size=10, **kw):
    ax.text(x, y, t, color=color, fontsize=size, **kw)


def dim(ax, a, b, t, offset):
    ax.annotate("", a, b, arrowprops={"arrowstyle": "<->", "color": GREY, "shrinkA": 0, "shrinkB": 0})
    label(
        ax,
        (a[0] + b[0]) / 2 + offset[0],
        (a[1] + b[1]) / 2 + offset[1],
        t,
        GREY,
        10,
        ha="center",
        va="center",
        rotation=90 if a[0] == b[0] else 0,
    )


def sheet():
    fig = plt.figure(figsize=(14, 9.9), facecolor="white")
    fig.text(
        0.055, 0.949, "OPENWELD     /     ARC ONE    +    METROLOGY", color=TEAL, size=12, weight="bold"
    )
    fig.text(
        0.945,
        0.949,
        "OW-G01     |     REV A     |     mm",
        color=INK,
        size=12,
        ha="right",
        weight="bold",
    )
    fig.text(0.055, 0.891, "Scanner calibration coupon", size=25, color=INK, weight="bold")
    fig.text(
        0.945,
        0.898,
        "DESIGN REVIEW ONLY     /     NO FABRICATION RELEASE",
        size=10,
        ha="right",
        color=ORANGE,
        weight="bold",
    )
    ax = fig.add_axes([0.055, 0.33, 0.89, 0.53])
    ax.set_aspect("equal")
    ax.set(xlim=(-72, 72), ylim=(-32, 32))
    ax.axis("off")
    ax.add_patch(Rectangle((-60, -24), 120, 48, facecolor="#f5f8fa", edgecolor=INK, lw=1.6))
    for x in (-50, 50):
        for y in (-16, 16):
            ax.add_patch(Circle((x, y), 3.3, facecolor="white", edgecolor=INK, lw=1.1))
            ax.plot([x - 4, x + 4], [y, y], color=GREY, lw=0.6)
            ax.plot([x, x], [y - 4, y + 4], color=GREY, lw=0.6)
    xx = [-60, 0, 60]
    yy = [root_y(i) for i in xx]
    ax.fill_between(
        xx,
        [y - HALF_WIDTH for y in yy],
        [y + HALF_WIDTH for y in yy],
        facecolor=PALE,
        edgecolor=TEAL,
        lw=1,
    )
    ax.plot(xx, yy, color=TEAL, lw=1.4)
    for x in STATIONS:
        hold = abs(x) in HOLD_OUT
        c = ORANGE if hold else TEAL
        ax.plot([x, x], [-11, 10], color=c, lw=0.6, ls="--")
        ax.plot(x, root_y(x), "D" if hold else "o", color=c, ms=6)
        label(ax, x, 10.8, f"{x:+d}", c, 9, ha="center", weight="bold")
    ax.plot([-60, 60], [0, 0], color=GREY, ls=":", lw=0.75)
    ax.plot([0, 0], [-24, 24], color=GREY, ls=":", lw=0.75)
    ax.plot(0, 0, "+", color=INK, ms=10)
    label(ax, 1.3, 1, "O", INK, 9)
    label(ax, -1, 18, "+Y", GREY, 10, ha="right")
    label(ax, 54, 1, "+X", GREY)
    for x in (-60, 60):
        ax.plot([x, x], [24, 30], color=GREY, lw=0.6)
    for y in (-24, 24):
        ax.plot([60, 68], [y, y], color=GREY, lw=0.6)
    dim(ax, (-60, 28), (60, 28), "120", (0, 1.5))
    dim(ax, (65, -24), (65, 24), "48", (1.6, 0))
    label(ax, -60, -29, "●   Fit stations", TEAL, 11, weight="bold")
    label(ax, -32, -29, "◆   Independent checks", ORANGE, 11, weight="bold")
    label(ax, 60, -29, "Station labels are X coordinates from O", GREY, 10, ha="right")
    fig.text(0.057, 0.295, "SECTION ALONG Y    /    DETAIL", color=INK, size=12, weight="bold")
    ax = fig.add_axes([0.053, 0.104, 0.38, 0.175])
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set(xlim=(-9, 9), ylim=(-3.5, 2.4))
    ax.fill_between([-8, -HALF_WIDTH, 0, HALF_WIDTH, 8], [-3] * 5, [0, 0, -DEPTH, 0, 0], color=PALE)
    ax.plot([-8, -HALF_WIDTH, 0, HALF_WIDTH, 8], [0, 0, -DEPTH, 0, 0], color=INK, lw=1.4)
    for x in (-HALF_WIDTH, HALF_WIDTH):
        ax.plot([x, x], [0, 1.6], lw=0.7, color=GREY)
    ax.plot([0, 7], [-DEPTH, -DEPTH], lw=0.7, color=GREY)
    dim(ax, (-HALF_WIDTH, 1.3), (HALF_WIDTH, 1.3), "8.50", (0, 0.48))
    dim(ax, (6.4, 0), (6.4, -DEPTH), "1.50", (0.46, 0))
    fig.text(0.48, 0.295, "NOMINAL GEOMETRY", color=INK, size=12, weight="bold")
    for j, t in enumerate(
        [
            "O is the center of the top face, at Z = 0. Stock thickness is 12.",
            "4 × Ø6.60 through at all combinations of X = ±50 and Y = ±16.",
            "Groove root     Y = 4.50 − 0.15 |X|      ·      Z = −1.50",
            "Align the coupon axes to the machine. Measure O independently.",
            "Check the actual root profile, burrs, mounting and optical visibility.",
        ]
    ):
        fig.text(0.48, 0.251 - 0.035 * j, t, size=11, color=INK)
    fig.text(
        0.055,
        0.045,
        "SCHEMATIC SCALE     /     The sharp root is idealized. Tolerances, material and metrology acceptance remain open.",
        size=10,
        color=GREY,
    )
    path = Path(__file__).parent / "out"
    path.mkdir(exist_ok=True)
    fig.savefig(path / "OW-G01.pdf", metadata={"CreationDate": None})
    plt.close(fig)


if __name__ == "__main__":
    sheet()
