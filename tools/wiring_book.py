"""CAB2 harness and CAB3 monitoring review drawings. Logical diagram only."""

# SPDX-License-Identifier: Apache-2.0
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyBboxPatch

from hardware.arc_one.cell.allocation import branches
from tools.cabinet_study import OUT, read, schedule

NAVY = "#153448"
TEAL = "#00706b"
AMBER = "#ad4223"


def page(n, title, desc):
    fig = plt.figure(figsize=(14, 9))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.axis("off")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)

    def label(x, y, s, size=11, color=NAVY, bold=False, align="left"):
        ax.text(
            x, y, s, ha=align, va="center", size=size, weight="bold" if bold else "normal", color=color
        )

    label(5, 93, "OPENWELD     /     ARC ONE     +     CABINET REVIEW", 13, TEAL, True)
    label(95, 93, f"CB   /   {n:02} of 06", 13, TEAL, True, "right")
    label(5, 86, title, 23, NAVY, True)
    label(5, 80, desc, 12)
    label(
        5,
        5,
        "HOLD     /     LOGICAL BOUNDARIES ONLY     /     NO FIELD WIRING OR PROTECTION RELEASE",
        11,
        AMBER,
        True,
    )
    return fig, ax, label


def generate():
    with PdfPages(OUT / "harness.pdf") as pdf:
        for i, a in enumerate(("X", "Y1", "Y2", "Z"), 1):
            fig, ax, label = page(
                i,
                f"{a}   /   Signal pair reservations",
                "Four conductors per group. Compare port identity at both ends before reviewing circuit compatibility.",
            )
            for j, bank in enumerate(("XD", "XE")):
                group = bank + "-" + a
                rows = [r for r in schedule() if r[3] == group]
                y = 74 - j * 30
                label(
                    5, y, group + "    /    " + ("Command" if j == 0 else "Feedback A/B"), 13, TEAL, True
                )
                for k, row in enumerate(rows):
                    z = y - 5.5 - k * 5.2
                    color = TEAL if row[4] == 1 else NAVY
                    for x0, x1 in ((22, 43), (56, 72)):
                        ax.plot([x0, x1], [z, z], color=color, lw=1.5)
                        ax.scatter([x0, x1], [z, z], color=color, s=12)
                    ax.add_patch(
                        FancyBboxPatch(
                            (43, z - 1.6), 13, 3.2, boxstyle="round,pad=0.25", fc="#e9f1f3", ec=color
                        )
                    )
                    label(5, z, row[1], 11, NAVY, True)
                    label(25, z + 1.4, f"{row[0]}    /    Pair {row[4]}", 9, color)
                    label(49.5, z, row[2], 11, color, True, "center")
                    label(64, z + 1.4, row[5], 10, color, True, "center")
                    label(74, z, row[6], 11, NAVY, True)
            label(
                5,
                15,
                "Command endpoints are unassigned logical inputs. Feedback index, alarm, screen and supply are separate FB4 review items.",
            )
            label(
                5,
                11,
                "Open checks    /    pin assignment, loading, isolation, polarity, cable type, shielding, terminal hardware, routing and EMC.",
                11,
                AMBER,
            )
            pdf.savefig(fig)
            plt.close(fig)
        fig, ax, label = page(
            5,
            "DC branches   /   interface schedule",
            "Port numbers refer to the CAB3 schematic. Each XP boundary is unresolved. The drawing omits the internal circuit.",
        )
        for x, title in zip(
            (5, 21, 40, 58, 77), ("Rail", "Source", "Boundary", "Load port", "Load"), strict=True
        ):
            label(x, 73, title, 12, TEAL, True)
        for j, (b, i, s, rail, load, terminal) in enumerate(branches()):
            y = 67 - 5.1 * j
            for x, text in zip(
                (5, 21, 40, 58, 77),
                (rail, s + f"   J{b}", terminal + f"   J{b}{i}", f"J{b}{i}0", load),
                strict=True,
            ):
                label(x, y, text)
            ax.plot([5, 94], [y - 2, y - 2], lw=0.6, color="#b7c9cd")
        label(
            5,
            18,
            "Keep drive power, protective circuits, process supply and extraction outside this diagram. Confirm all site and vendor interfaces.",
        )
        label(
            5,
            13,
            "EMC review    /    Resolve separation of drive, sensor and data routes. Document return paths, bonding and shield terminations.",
        )
        pdf.savefig(fig)
        plt.close(fig)
        fig, ax, label = page(
            6,
            "Load and fault sensitivity",
            "Unknown branches prevent a complete power or temperature estimate. Modeled thermal resistance and losses are hypothetical.",
        )
        for i, r in enumerate(read(OUT / "loads.csv")):
            label(5, 71 - i * 6, r["rail"], 12, TEAL, True)
            label(21, 71 - i * 6, r["known_load_W"] + " W", 12, NAVY, True)
            label(40, 71 - i * 6, r["unresolved"])
        plot = fig.add_axes((0.09, 0.17, 0.37, 0.31))
        for i, ratio in enumerate(("0.8", "0.9")):
            for fraction in ("0.25", "0.75"):
                data = [
                    r
                    for r in read(OUT / "thermal.csv")
                    if r["efficiency"] == ratio and r["fraction_inside"] == fraction
                ]
                plot.plot(
                    [float(r["K_per_W"]) for r in data],
                    [float(r["rise_K"]) for r in data],
                    marker="o",
                    color=(NAVY, TEAL)[i],
                    ls="-" if fraction == "0.75" else "--",
                    label=f"η {ratio}  /  inside {fraction}",
                )
        plot.set(xlabel="Assumed K/W", ylabel="Model rise (K)")
        plot.legend(frameon=False, fontsize=8)
        label(53, 48, "Monitor blind spot", 14, AMBER, True)
        label(
            53,
            40,
            "11 of 72 Boolean scenarios conceal a loss.\nA simulated high reading can mask a lost branch.\nThe model assumes independent monitor inputs.",
        )
        label(53, 30, "Detached pair tests", 14, TEAL, True)
        label(
            53,
            21,
            "48 within-bundle swaps change endpoint identity.\nUse the swap register for review. Actual continuity,\ninsulation and signal performance remain unknown.",
        )
        pdf.savefig(fig)
        plt.close(fig)


if __name__ == "__main__":
    generate()
