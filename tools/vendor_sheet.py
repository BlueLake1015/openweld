"""Generate review sheets from measured fit and bench results, without embedded OEM models."""

# SPDX-License-Identifier: Apache-2.0
import json

import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Circle, Rectangle

from tools.vendor_review import FIT, OUT, read

NAVY = "#153448"
TEAL = "#00706b"
AMBER = "#ad4223"


def page(n, title, desc, notes):
    fig = plt.figure(figsize=(14, 9))
    fig.text(
        0.055,
        0.923,
        "OPENWELD     /     ARC ONE     +     VENDOR INTERFACES",
        size=13,
        color=TEAL,
        weight="bold",
    )
    fig.text(0.945, 0.923, f"V70   /   {n:02} of 03", ha="right", size=13, color=TEAL, weight="bold")
    fig.text(0.055, 0.85, title, size=24, color=NAVY, weight="bold")
    fig.text(0.055, 0.804, desc, color=NAVY, size=12)
    for i, (label, message) in enumerate(notes):
        y = 0.714 - 0.15 * i
        fig.text(0.565, y, label, size=14, color=TEAL, weight="bold")
        fig.text(0.565, y - 0.028, message, va="top", linespacing=1.5, size=11, color=NAVY)
    fig.text(
        0.055,
        0.05,
        "ENGINEERING HOLD     /     NO FIELD OR FABRICATION RELEASE     /     DO NOT SCALE",
        size=11,
        color=AMBER,
        weight="bold",
    )
    ax = fig.add_axes((0.095, 0.175, 0.42, 0.55))
    ax.spines[["right", "top"]].set_visible(False)
    ax.tick_params(colors=NAVY)
    return fig, ax


def generate():
    data = json.loads((FIT / "fit.json").read_text())
    with PdfPages(OUT / "interfaces.pdf") as pdf:
        fig, ax = page(
            1,
            "MB25   /   Registration to T32",
            "Front projection of the scanner bounding box. Head-local coordinates in millimetres. Positive vertical is STEP Y.",
            [
                (
                    "Mounting axes",
                    "Centres (53.5, 90.5), (153.5, 90.5) and (153.5, 162).\nT32 has matching axes. Hole fit remains open.",
                ),
                (
                    "Optical field",
                    "Field markers intersect the sacrificial pane only.\nTest transmission, reflections and contamination.\nThe field includes reference geometry.",
                ),
                (
                    "Flat coupon sensitivity",
                    "950 modeled exposures lie in the nominal range.\nZ 128 puts flat stock 116 mm from the datum.\nThe 77.5–92.5 mm range excludes this height.",
                ),
                (
                    "Open design items",
                    "Confirm the exact blue variant, mated connectors,\nthermal protection and the Fronius stack.\nThe 29-solid local assembly retains a torch proxy.",
                ),
            ],
        )
        s = data["scanner"]
        x, y, _, a, b, _ = s["body_bounds_mm"]
        ax.add_patch(Rectangle((x, y), a - x, b - y, fc="#eaf4f5", ec=TEAL, lw=2))
        for i, (u, v) in enumerate(s["bores_mm"], 1):
            ax.add_patch(Circle((u, v), 2.75, fc="white", ec=NAVY))
            ax.text(u + (6 if i == 1 else -11), v - 1, str(i), color=NAVY, weight="bold")
        ax.plot([60, 60], [0, 85], color=AMBER, lw=2)
        ax.plot([48.5, 162.5], [66, 66], lw=3, color="#597db0")
        ax.text(80, 57, "S04 pane", color="#365888")
        ax.text(68, 28, "X 60 laser axis", color=AMBER)
        ax.text(105, 126, "MB25 envelope", ha="center", color=NAVY, weight="bold")
        ax.set(
            xlim=(18, 193), ylim=(-10, 189), xlabel="Local X (mm)", ylabel="Local Y (mm)", aspect="equal"
        )
        pdf.savefig(fig)
        plt.close(fig)

        fig, ax = page(
            2,
            "D70   /   Side pattern gauge",
            "90 × 160 × 4 mm study plate. Local origin at bottom left. The four cabinet views share one gauge geometry.",
            [
                (
                    "Four holes",
                    "Ø3.5 nominal. X 33.75 and 56.25. Y 24 and 136.\nSpacing 22.5 × 112. Check fit with the ordered drive.",
                ),
                (
                    "Four drive placements",
                    "Rotated 90 degrees about STEP Z. The gauge\nbacks each EM542S model in the virtual cabinet.\nSee D70.csv for all 16 translated centres.",
                ),
                (
                    "Limits",
                    "Body boxes fit the reserved bays. No fasteners,\ncable exits, cooling gaps or wire bends verified.\nNo drilling of the existing backplate is specified.",
                ),
                (
                    "Direct connection unresolved",
                    "The published drive and controller voltage limits\ndo not establish compatibility. The cabinet study\ncontains no approved power or safety circuit.",
                ),
            ],
        )
        ax.add_patch(Rectangle((0, 0), 90, 160, fc="#eaf4f5", ec=NAVY, lw=2))
        for r in read(FIT / "D70.csv")[:4]:
            x, y = float(r["local_x"]), float(r["local_y"])
            ax.add_patch(Circle((x, y), 1.75, fc="white", ec=TEAL, lw=1.5))
            ax.plot([x - 4, x + 4], [y, y], color=TEAL, lw=0.6)
            ax.plot([x, x], [y - 4, y + 4], color=TEAL, lw=0.6)
        ax.text(45, 80, "D70", color=TEAL, ha="center", weight="bold", size=16)
        ax.set(
            xlim=(-8, 98),
            ylim=(-8, 168),
            xlabel="X (mm)",
            ylabel="Y (mm)",
            aspect="equal",
            xticks=[0, 33.75, 56.25, 90],
            yticks=[0, 24, 136, 160],
        )
        pdf.savefig(fig)
        plt.close(fig)

        rows = read(OUT / "alias.csv")
        fig, ax = page(
            3,
            "OWLAT2   /   Encoder timing limit",
            "Host-only counterexample using a 100 kHz sampler and assumed positive edges 1,038 ns apart. No hardware involved.",
            [
                (
                    "Controller screen",
                    "Only the 01 clock option meets the nominal 3 MHz\ncount-rate screen at the specified 1 m cable.\nConfirm actual firmware, cable length and jitter.",
                ),
                (
                    "Recorder screen",
                    "A 10 µs sample interval can miss multiple edges.\nThree positive steps may appear as one negative\nstep. Four may return to the same A/B state.",
                ),
                (
                    "Interpretation",
                    "Twenty relative start offsets per burst size. These\nare constructed inputs to a partial capture. Counts\nare examples, not failure probabilities.",
                ),
                (
                    "Open verification",
                    "Compare against independent capture equipment\nand a validated common clock. Keep all physical\nposition claims on hold.",
                ),
            ],
        )
        positions = [1, 2, 3, 4]
        bottom = [0] * 4
        for label, color, match in [
            ("Correct", TEAL, lambda r: r["recorded_count"] == r["edges"]),
            ("Phase fault", "#647b98", lambda r: r["state"] == "phase fault"),
            (
                "Wrong count",
                AMBER,
                lambda r: r["state"] == "partial" and r["recorded_count"] != r["edges"],
            ),
        ]:
            counts = [sum(int(r["edges"]) == j and match(r) for r in rows) for j in positions]
            ax.bar(positions, counts, bottom=bottom, color=color, width=0.63, label=label)
            for x, v, l in zip(positions, counts, bottom, strict=True):
                if v:
                    ax.text(x, l + v / 2, str(v), color="white", ha="center", va="center", weight="bold")
            bottom = [l + v for l, v in zip(bottom, counts, strict=True)]
        ax.set(
            xticks=positions,
            yticks=range(0, 21, 5),
            ylim=(0, 22),
            xlabel="Transitions in synthetic burst",
            ylabel="Number of timing offsets",
        )
        ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.08), frameon=False)
        pdf.savefig(fig)
        plt.close(fig)


if __name__ == "__main__":
    generate()
