"""E24 assembly views, terminal drawings and top-side placement references."""

# SPDX-License-Identifier: Apache-2.0
import cadquery as cq
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

from tools.pilot_cabinet import read
from tools.terminal_review import CELL, schedule

from .conversion_sheet import NAVY, TEAL, sheet
from .extension import OUT


def page(title, desc):
    fig = plt.figure(figsize=(14, 9))
    fig.text(
        0.055,
        0.923,
        "OPENWELD     /     ARC ONE     +     E24     /     ELECTRICAL REVIEW",
        color=TEAL,
        weight="bold",
        size=13,
    )
    fig.text(0.055, 0.85, title, color=NAVY, weight="bold", size=24)
    fig.text(0.055, 0.805, desc, color=NAVY, size=12)
    fig.text(
        0.055,
        0.045,
        "HOLD     /     ENGINEERING REVIEW ONLY     /     NO FIELD CONNECTION OR FABRICATION RELEASE",
        weight="bold",
        color="#a2481e",
    )
    return fig


def drawings():
    with PdfPages(OUT / "E24.pdf") as pdf:
        for i, (name, title, notes) in enumerate(
            [
                (
                    "G10",
                    "Front leaves and right cover",
                    [
                        (
                            "G11   /   Right side",
                            "1276 × 1746 × 2 blank. Six Ø6.6 bores.\nPosition on the outer face of the frame.",
                        ),
                        (
                            "G12   /   Front pair",
                            "Mirror the 636 × 1746 × 2 leaves about centre.\nNominal gap 4. Two Ø5.5 bores reserve a handle.",
                        ),
                        (
                            "G13   /   Backing plates",
                            "Eight 70 × 80 × 5 blanks, four per leaf.\nØ6.6 on 40 × 50 centres. No hinge mechanism.",
                        ),
                        (
                            "Open interfaces",
                            "Confirm the frame span, access past middle rail,\nretention, optical protection and interlocking.",
                        ),
                    ],
                ),
                (
                    "F10B",
                    "Fixture with opposing end stops",
                    [
                        (
                            "F12B   /   Replacement deck",
                            "Use this deck in place of F12. Datum at deck centre.\nThrough geometry of the original fixture is retained.",
                        ),
                        (
                            "Four provisional pilot bores",
                            "X +64, Y ±23 and ±30. Ø3.3 to depth 12 from top.\nVerify thread, swarf clearance and engagement.",
                        ),
                        (
                            "F17   /   Two removable stops",
                            "22 × 15 × 4, Ø4.5 at (14,4) and (14,11).\nInner faces at X +50 opposite the F14 locators.",
                        ),
                        (
                            "Review only",
                            "Zero nominal end play. Check coupon tolerance,\nexpansion, loading clearance and clamp access.",
                        ),
                    ],
                ),
                (
                    "C10",
                    "X service carrier envelope",
                    [
                        (
                            "Centreline",
                            "590 developed length. Bend radius 60.\n40 wide × 20 deep reserved section.",
                        ),
                        (
                            "C11   /   Two end plates",
                            "60 × 50 × 5, four Ø5.5 holes on 40 × 30 centres.\nFixed end at STEP X 240. Moving end follows X.",
                        ),
                        (
                            "Motion study",
                            "Shown at pilot X 190. Check other sampled\npositions in screen.csv. Solid represents swept cable space.",
                        ),
                        (
                            "Open interfaces",
                            "No links, supports or hoses selected. Check bend,\nfill, strain relief and the remaining Y and Z paths.",
                        ),
                    ],
                ),
                (
                    "CAB2",
                    "Cabinet and lower signal rail",
                    [
                        (
                            "Space allocation",
                            "1000 × 1200 × 350 open-front study.\nDatum at bottom left viewed from front.",
                        ),
                        (
                            "Signal rail",
                            "330 × 35 reservation at (65,115). Terminal pitch 9.\nFirst left edge at X 75. Second bank starts at X 237.",
                        ),
                        (
                            "Cross-reference",
                            "XD and XE positions run left to right, 01 through 16.\nSee next sheets and CAB2/terminals.csv.",
                        ),
                        (
                            "Engineering hold",
                            "Auxiliary, power and protective circuits are unresolved.\nCheck duct space, terminals, cooling and segregation.",
                        ),
                    ],
                ),
            ],
            1,
        ):
            s = cq.importers.importStep(str(OUT / (name + ".step"))).val()
            sheet(
                pdf,
                i,
                name + "    /    " + title,
                "E24   •   Geometry study    /    see blanks.csv for hole centres from the lower left of each flat blank",
                s,
                notes,
                s if i == 2 else None,
            )
        for bank, title in enumerate(["XD    /    Command pairs", "XE    /    Feedback pairs"]):
            fig = page(
                title,
                "Proposed signal positions only. See LC-01, LC-02 and OW-FB4 for scope. Index, supply, returns and shields omitted.",
            )
            for j, (wire, port, terminal, bundle, pair, signal, end, _) in enumerate(
                schedule()[16 * bank : 16 * bank + 16]
            ):
                y = 0.74 - 0.041 * j
                for x, t in [
                    (0.055, wire),
                    (0.145, port),
                    (0.37, terminal),
                    (0.51, signal),
                    (0.63, f"{bundle}  ·  P{pair}"),
                    (0.77, end),
                ]:
                    fig.text(
                        x,
                        y,
                        t,
                        size=11,
                        weight="bold" if x == 0.37 else "normal",
                        color=NAVY if j // 4 % 2 == 0 else TEAL,
                    )
                for x in [0.28, 0.435, 0.58, 0.72]:
                    fig.add_artist(
                        plt.Line2D(
                            [x, x + 0.044],
                            [y + 0.005] * 2,
                            transform=fig.transFigure,
                            color=TEAL,
                            lw=1,
                            marker="o",
                            ms=3,
                        )
                    )
            pdf.savefig(fig)
            plt.close(fig)
        for f in sorted(CELL.glob("OW-*/parts.csv")):
            fig = page(
                f.parent.name + "    /    Top placement",
                "KiCad footprint origins in mm. Cross-check pin 1 on layers.pdf. Orange marks unpopulated positions.",
            )
            a = fig.add_axes((0.05, 0.11, 0.61, 0.65))
            a.set_aspect("equal")
            groups = {}
            for r in read(f):
                x, y = map(float, (r["x_mm"], r["y_mm"]))
                color = "#b64210" if "DNP" in r["value"] else TEAL
                a.scatter(x, y, s=12, color=color)
                a.annotate(
                    r["ref"],
                    (x, y),
                    xytext=(3, 0),
                    textcoords="offset points",
                    va="center",
                    fontsize=7,
                    color=color,
                )
                groups.setdefault(r["value"] + "   /   " + r["footprint"], []).append(r["ref"])
            a.margins(0.13)
            a.invert_yaxis()
            a.grid(alpha=0.15)
            for j, (label, refs) in enumerate(groups.items()):
                fig.text(
                    0.67,
                    0.75 - j * 0.64 / len(groups),
                    f"{len(refs):2} ×   {label}",
                    color=NAVY,
                    size=10,
                )
            pdf.savefig(fig)
            plt.close(fig)


if __name__ == "__main__":
    drawings()
