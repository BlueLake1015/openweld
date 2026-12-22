"""Plot review drawings from the station model. Requires CadQuery, CairoSVG and matplotlib."""

# SPDX-License-Identifier: Apache-2.0
from io import BytesIO

import cadquery as cq
import cairosvg
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Circle, Rectangle

from .station import BOLTS, OUT, POST, encoder, fixture

NAVY = "#153448"
BLUE = "#116790"
GOLD = "#b24a1f"
LIGHT = "#e3f0f3"


def page(pdf, number, title, tag, parts, limits):
    fig = plt.figure(figsize=(16.5, 11.7), facecolor="white")

    def label(x, y, t, size=13, c=NAVY, bold=False):
        fig.text(x, y, t, color=c, fontsize=size, weight="bold" if bold else "regular", va="top")

    label(0.05, 0.95, "OPENWELD     /     ARC ONE      +      MECHANICAL REVIEW", 13, BLUE, True)
    label(0.05, 0.91, title, 28, NAVY, True)
    label(0.05, 0.855, tag, 14)
    label(0.805, 0.949, f"REV A     •     {number} / 02", 13, BLUE, True)
    label(0.05, 0.06, "REVIEW ONLY    /    NO FABRICATION RELEASE", 12, GOLD, True)
    label(0.6, 0.06, "Millimetres     •     Nominal geometry     •     Do not scale", 12)
    ax = fig.add_axes([0.055, 0.33, 0.51, 0.46])
    ax.set_aspect("equal")
    ax.set_xlim(*limits[0])
    ax.set_ylim(*limits[1])
    ax.tick_params(labelsize=9, colors=BLUE)
    ax.grid(color="#e7edf1", linewidth=0.65)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_color("#b0c9d1")
    obj = cq.Compound.makeCompound([s for s, _ in parts.values()])
    obj = obj.rotate((0, 0, 0), (0, 0, 1), -13).rotate((0, 0, 0), (1, 0, 0), -57)
    svg = cq.exporters.getSVG(
        obj,
        {
            "width": 1700,
            "height": None,
            "marginLeft": 70,
            "marginTop": 35,
            "showAxes": False,
            "showHidden": False,
            "strokeColor": (17, 81, 120),
            "projectionDir": (0, 0, 1),
            "strokeWidth": 0.63,
        },
    )
    data = cairosvg.svg2png(bytestring=svg.encode())
    image = fig.add_axes([0.055, 0.083, 0.51, 0.206])
    image.imshow(plt.imread(BytesIO(data), format="png"))
    image.axis("off")

    def block(y, heading, t):
        label(0.605, y, heading, 15, BLUE, True)
        label(0.605, y - 0.037, t, 12)

    def finish():
        pdf.savefig(fig)
        fig.savefig(OUT / ("fixture.png" if number == "01" else "encoder.png"), dpi=115)
        plt.close(fig)

    return ax, block, finish


def rect(ax, x, y, w, h, fill="none", c=BLUE):
    ax.add_patch(Rectangle((x, y), w, h, facecolor=fill, edgecolor=c, lw=1.5))


def draw():
    with PdfPages(OUT / "station-review.pdf") as pdf:
        ax, note, save = page(
            pdf,
            "01",
            "F10   /   Square-butt coupon fixture",
            "Plan view at plate centre. X runs along the joint. Local +Y maps to the negative source Z direction.",
            fixture(),
            [(-140, 140), (-87, 87)],
        )
        rect(ax, -127, -76.2, 254, 152.4, LIGHT)
        rect(ax, -90, -70, 180, 140, "white")
        for y in (-50, 0):
            rect(ax, -50, y, 100, 50, "#fff4d9", GOLD)
        for y in (-68, 35):
            rect(ax, -55, y, 110, 33, LIGHT)
        for x, y in BOLTS:
            for r in (7.5, 4.5):
                ax.add_patch(Circle((x, y), r, facecolor="white", edgecolor=BLUE))
        for y in (-56, 56):
            for x in (-36, 36):
                ax.add_patch(Circle((x, y), 3.3, facecolor="white", edgecolor=BLUE))
        for y in (-20, 20):
            ax.add_patch(Circle((-52, y), 2, facecolor=GOLD))
        ax.plot([-47, 47], [0, 0], color=GOLD, lw=3)
        ax.text(0, 7, "94 mm nominal pass", ha="center", color=GOLD, fontsize=11)
        ax.text(0, 48, "F13", ha="center", color=BLUE, weight="bold")
        ax.text(0, -55, "F13", ha="center", color=BLUE, weight="bold")
        ax.set_xticks(range(-120, 121, 20))
        ax.set_yticks(range(-80, 81, 20))
        note(
            0.792,
            "01    Base and posts",
            f"F10   254 × 152.4 × 19.05. Four M8 × 1.25 through taps\nat X ±73, Y ±48. Model shows Ø6.8 pilots.\nF11   Two 28 × 130 × {POST:.3f} posts centred at X ±73.\nEach has two Ø9 through holes on the same pattern.",
        )
        note(
            0.638,
            "02    Deck and root relief",
            "F12   180 × 140 × 16. Four Ø9 holes at post locations\nwith Ø15 counterbores 9 deep from above. Centre a\n112 × 6 recess 4 deep along X. Four M6 × 1 taps at\nX ±36, Y ±56 through the deck. Ø5 pilots modeled.",
        )
        note(
            0.485,
            "03    Clamps and end stops",
            "F13   Two 110 × 33 bars. Thickness 10 plus a 1 high,\n5 wide outer heel. Two Ø6.6 holes per bar match the\ndeck taps. F14   Two Ø4 × 12 stops at X −52, Y ±20.\nNominal hole depth 10. Fit and retention unresolved.",
        )
        note(
            0.335,
            "04    Contact stack",
            "Two 100 × 50 × 1 coupons abut at Y zero. Nominal\nthread reach is 16.1 for M8 × 80 and 9 for M6 × 20\nwithout washers. Fasteners are omitted from this view.",
        )
        note(
            0.205,
            "05    Inspection hold",
            "Replace the stock raised substrate only. Confirm base\nretention, flatness, clamping force, shield clearance,\nthermal distortion and fastener stack before release.",
        )
        save()
        ax, note, save = page(
            pdf,
            "02",
            "E10   /   Optical readhead adjuster",
            "Side view at plate centreline. Vertical dimensions from the substrate. Interface study for one axis.",
            encoder(),
            [(-32, 32), (-3, 42)],
        )
        rect(ax, -25, 1.5, 50, 36, LIGHT)
        rect(ax, -17.5, 2.3, 35, 10, "none", GOLD)
        ax.plot([-32, 32], [0.4, 0.4], lw=2, c=BLUE)
        ax.plot([-32, 32], [0, 0], lw=1, c=NAVY)
        for x in (-16, 16):
            for a, b, w in [
                ([x - 1.75, x + 1.75], [28, 28], 5.5),
                ([x * 11.5 / 16] * 2, [4.05, 5.55], 2.9),
            ]:
                # Nominal slots with rounded ends.
                from matplotlib.patches import FancyBboxPatch

                ax.add_patch(
                    FancyBboxPatch(
                        (min(a) - w / 2, min(b) - w / 2),
                        max(a) - min(a) + w,
                        max(b) - min(b) + w,
                        boxstyle=f"round,pad=0,rounding_size={w / 2}",
                        edgecolor=BLUE,
                        facecolor="white",
                        mutation_aspect=1,
                    )
                )
        ax.text(0, 17, "50 × 36 × 4", ha="center", color=BLUE, weight="bold")
        ax.text(0, 8, "Readhead envelope", ha="center", color=GOLD)
        note(
            0.792,
            "01    E10 plate",
            "Two 9 × 5.5 horizontal slots at X ±16 and height 28.\nTwo 4.4 × 2.9 vertical slots at X ±11.5 and height 4.8.\nAll four slots pass through. The lower edge is 1.5\nabove the substrate in the nominal assembly.",
        )
        note(
            0.638,
            "02    Interface",
            "Nominal 23 pitch and M2.5 head threads. Body shown\nas a 35 × 13.5 × 10 envelope. Verify fastener reach,\ncounterbores, washer bearing and tool access against\nthe selected mating face. No screw geometry supplied.",
        )
        note(
            0.485,
            "03    Scale study",
            "The 180 scale length and 156 carrier apply only to the\nshort bench study. The carrier is shown as one slab.\nCheck the calibration gap to the reading surface and\nfull travel tolerances against the supplier drawing.",
        )
        note(
            0.335,
            "04    Site adaptation",
            "Upper slots have no matching gantry-side adapter yet.\nConfirm bracket stiffness, cable flex and protection\nfrom spatter, fume and contamination on all four axes.",
        )
        note(
            0.205,
            "05    Source",
            "Renishaw QUANTiC RTLC40 / FASTRACK\nM-9417-9248-05-A, pages 11–12. Original review\ngeometry. Use the vendor model for final fit.",
        )
        save()


if __name__ == "__main__":
    draw()
