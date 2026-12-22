"""Generate T30 drawings and the head-only load screen from the review geometry."""

# SPDX-License-Identifier: Apache-2.0
import json
from io import BytesIO

import cadquery as cq
import cairosvg
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages

from tools.pilot_cabinet import read, write

from .conversion import FEET, LEAD, LINKS, OUT, SHELF, sensor_bores

NAVY = "#153448"
TEAL = "#00706b"


def projection(obj, axis):
    svg = cq.exporters.getSVG(
        obj,
        {
            "width": 1200,
            "height": None,
            "marginLeft": 25,
            "marginTop": 25,
            "showAxes": False,
            "showHidden": False,
            "strokeColor": (20, 66, 93),
            "projectionDir": axis,
            "strokeWidth": 0.55,
        },
    )
    return plt.imread(BytesIO(cairosvg.svg2png(bytestring=svg.encode())), format="png")


def sheet(pdf, n, title, desc, model, notes, second=None):
    fig = plt.figure(figsize=(14, 9))
    fig.text(
        0.055,
        0.923,
        "OPENWELD     /     ARC ONE     +     MECHANICAL REVIEW",
        size=13,
        color=TEAL,
        weight="bold",
    )
    fig.text(0.855, 0.923, f"A   /   {n:02} of 04", size=13, color=TEAL, weight="bold")
    fig.text(0.055, 0.85, title, size=24, color=NAVY, weight="bold")
    fig.text(0.055, 0.805, desc, color=NAVY, size=12)
    items = [(model, (0.055, 0.105, 0.48, 0.65), (0, 0, 1))]
    if second:
        items = [
            (model, (0.055, 0.44, 0.49, 0.33), (0, 0, 1)),
            (second, (0.055, 0.095, 0.49, 0.29), (0, 1, 0)),
        ]
    if n == 1:
        items = [(model, (0.055, 0.105, 0.48, 0.65), (-0.7, 0.45, 1))]
    for obj, pos, axis in items:
        ax = fig.add_axes(pos)
        ax.imshow(projection(obj, axis))
        ax.axis("off")
    for j, (headline, body) in enumerate(notes):
        y = 0.73 - 0.158 * j
        fig.text(0.566, y, headline, color=TEAL, size=14, weight="bold")
        fig.text(0.566, y - 0.036, body, color=NAVY, size=11, va="top", linespacing=1.45)
    fig.text(
        0.055,
        0.045,
        "NOMINAL MILLIMETRES    /    NO FABRICATION RELEASE    /    DO NOT SCALE",
        size=11,
        color="#a2481e",
        weight="bold",
    )
    pdf.savefig(fig)
    plt.close(fig)


def loads():
    rows = read(OUT / "head.csv")
    budget = []
    for r in rows:
        k = r["name"]
        if k.startswith(("T3", "S03", "S05", "S07")):
            mass = float(r["mm3"]) * 2.7e-6
            source = "assumed 2700 kg/m3"
        elif k == "S04-sacrificial-pane":
            mass = float(r["mm3"]) * 2.5e-6
            source = "assumed 2500 kg/m3"
        elif k == "S1-clearance":
            mass = 0.415
            source = "vendor without cable"
        elif k == "CB1-space":
            mass = 1.0
            source = "vendor PAP family"
        else:
            mass = ""
            source = "unknown"
        budget.append(
            [
                k,
                mass if mass == "" else round(mass, 6),
                *[float(r[a]) for a in ("cx", "cy", "cz")],
                source,
            ]
        )
    write(OUT / "head-loads.csv", ["part", "assumed_kg", "x_mm", "y_mm", "z_mm", "basis"], budget)
    base = np.array([v[1:5] for v in budget if v[1] != ""])
    result = {
        "machine_release": False,
        "partial_kg": round(float(base[:, 0].sum()), 4),
        "unknown_envelopes": [v[0] for v in budget if v[1] == ""],
        "cases": [],
    }
    # Hypothetical combined allowances for the remaining head parts and hose weight.
    for mass in (0, 1.5, 3):
        data = np.vstack((base, [mass, 0, 245, 0]))
        cog = np.average(data[:, 1:], axis=0, weights=data[:, 0])
        total = float(data[:, 0].sum())
        moment = total * 9.80665 * np.hypot(cog[0], cog[2] + 120) / 1000
        result["cases"].append(
            {
                "additional_kg": mass,
                "kg": round(total, 4),
                "cog_mm": cog.round(3).tolist(),
                "static_moment_Nm": round(float(moment), 4),
            }
        )
    (OUT / "load-study.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def verify_bores(rows):
    """Check machined cylinders and the T30 relief against the exported part files."""
    actual = []
    for part in ("T30", "T31", "T32", "T33", "T34"):
        solid = cq.importers.importStep(str(OUT / (part + ".step"))).val()
        if part == "T30":
            corners = {tuple(round(t, 3) for t in v.Center().toTuple()) for v in solid.Vertices()}
            if not {(23, 0, 10), (23, 143, 10), (0, 143, 10), (138, 142, 10)} <= corners:
                raise ValueError("T30 relief dimensions changed")
        for face in solid.Faces():
            if face.geomType() != "CYLINDER":
                continue
            radius = face._geomAdaptor().Radius()
            if part in ("T33", "T34") and radius > 5:
                continue
            bb = face.BoundingBox()
            c = face.Center()
            along_y = abs(face._geomAdaptor().Axis().Direction().Y()) > 0.9999
            actual.append(
                [
                    part,
                    "Y" if along_y else "Z",
                    round(c.x, 4),
                    round(c.z if along_y else c.y, 4),
                    round(2 * radius, 4),
                    round(bb.ylen if along_y else bb.zlen, 4),
                ]
            )
    if sorted(actual) != sorted(rows):
        raise ValueError("bore schedule disagrees with STEP")


def holes():
    rows = []

    def pattern(part, axis, centres, diam, depth):
        rows.extend([part, axis, x, y, diam, depth] for x, y in centres)

    pattern("T30", "Z", [(x + 68, y - 190) for x, y in FEET], 5.5, 10)
    pattern("T30", "Z", [(x + 68, y - 190) for x, y in SHELF + LINKS], 6.6, 10)
    pattern("T31", "Z", [(x + 68, y - 350) for x, y in SHELF], 6.6, 12)
    pattern("T31", "Y", [(68, 90)], 54, 12)
    pattern("T32", "Z", [(x - 40, y - 80) for x, y in LINKS], 6.6, 6)
    pattern("T32", "Z", [(x - 40, y - 80) for x, y in sensor_bores(LEAD)], 5.5, 6)
    pattern("T32", "Z", [(6, 5), (65, 5)], 3.4, 6)
    pattern("T33", "Z", [(10, 10)], 6.6, 110)
    pattern("T34", "Z", [(9, 9)], 5.5, 20)
    verify_bores(rows)
    write(OUT / "bores.csv", ["part", "axis", "x_mm", "y_or_z_mm", "diameter_mm", "through_mm"], rows)
    return rows


if __name__ == "__main__":
    report = loads()
    holes()

    def model(name):
        return cq.importers.importStep(str(OUT / (name + ".step"))).val()

    with PdfPages(OUT / "T30-review.pdf") as pdf:
        sheet(
            pdf,
            1,
            "T30    /    Head and scanner layout",
            "60 mm optical lead    •    Nominal straight torch envelope    •    X travel, Y up, Z forward in local STEP",
            model("T30-head"),
            [
                (
                    "Mounting datum",
                    "Tip at (0, 0, 0). Extrusion face at Z = −120.\nThe Z column moves down 40 relative to the\noriginal model at the same tip position.",
                ),
                (
                    "Axial layout",
                    "Body and nozzle space 300. Coupling allowance 40.\nCollision device space Ø115 × 90. Upper shelf\nunderside at Y = 430. Verify the complete stack.",
                ),
                (
                    "Partial head mass",
                    f"{report['partial_kg']:.3f} kg for identified and assumed contributions.\nExcludes torch, coupler, fasteners, air knife and\nhose loads. See head-loads.csv for assumptions.",
                ),
                (
                    "Open interfaces",
                    "Confirm scanner focus and optical cone, insulating\nflange, fastener engagement and moving services.\nNo structural or protective qualification.",
                ),
            ],
        )
        sheet(
            pdf,
            2,
            "T30    /    Spine and T34 seats",
            "View from +Z    •    Origin at the lower left of the bounding rectangle    •    All dimensions nominal",
            model("T30"),
            [
                (
                    "Spine blank",
                    "231 × 252 × 10. Lower left relief 23 × 143.\nUpper right relief 93 × 110. Central opening\n30 × 62 starts at (53, 45).",
                ),
                (
                    "Extrusion seats",
                    "4 × Ø5.5 through at X = 38, 98 and Y = 20, 130.\nFour T34 seats Ø18 × 20 with Ø5.5 through.\nConfirm actual extrusion slot geometry.",
                ),
                (
                    "T31 interface",
                    "4 × Ø6.6 through at X = 20, 116 and Y = 175, 222.\nCheck access behind the spine and allowance\nfor insulation and mounting hardware.",
                ),
                (
                    "Scanner support",
                    "4 × Ø6.6 through at X = 154, 211 and Y = 35, 102.\nT33 spacers connect these to the scanner carrier.\nVerify stiffness, tolerance and bolt preload.",
                ),
            ],
        )
        shelf = model("T31")
        sheet(
            pdf,
            3,
            "T31    /    Upper flange blank",
            "Front and top views    •    Coordinate origin at the minimum X, Y, Z of the individual part STEP",
            shelf,
            [
                (
                    "Section",
                    "136 wide × 92 high × 155 deep.\nBack and top thickness 12. One-piece study.\nTool radii and material remain open.",
                ),
                (
                    "Back face",
                    "4 × Ø6.6 through at X = 20, 116 and Y = 15, 62.\nMatches the four upper holes in T30.",
                ),
                (
                    "Top face",
                    "Ø54 through along Y at X = 68 and Z = 90.\nPassage is an assumption. Check hose routing,\nconnector clearance and bend radius.",
                ),
                (
                    "Unfinished flange",
                    "No OEM retention holes defined. The collision\ndevice cannot be fastened as drawn. Obtain the\nmating pattern, insulator and load limits.",
                ),
            ],
            shelf,
        )
        sheet(
            pdf,
            4,
            "T32    /    Scanner carrier and T33 posts",
            "View from +Z    •    Origin at lower left of individual STEP    •    S07 cover and S03 window retained",
            model("T32"),
            [
                (
                    "Carrier blank",
                    "129 × 232 × 6. Upper left relief 28 × 123.\nLower window 76 × 46 at (26, 26).\nUpper window 24 × 86 at (62, 127).",
                ),
                (
                    "Support pattern",
                    "4 × Ø6.6 through at X = 46, 103 and Y = 145, 212.\nFour T33 posts Ø20 × 110 with Ø6.6 through.\nFastener type and length unresolved.",
                ),
                (
                    "Sensor and window frame",
                    "3 × Ø5.5 through at (13.5, 10.5), (113.5, 10.5)\nand (113.5, 82). Two Ø3.4 frame holes at\n(6, 5) and (65, 5).",
                ),
                (
                    "Inspection before release",
                    "Confirm edge distances and access with actual\nhardware. Review corners, protective window,\nthermal drift and isolation before detailing.",
                ),
            ],
        )
