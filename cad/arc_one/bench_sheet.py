"""Drawing set for review of S07, B20 and B22. No fabrication release."""

# SPDX-License-Identifier: Apache-2.0
import subprocess
import tempfile
from pathlib import Path

import cadquery as cq
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle

from tools.fixture_study import harness

from .bench import OUT, bounds, sensor_bores

NAVY = "#153448"
TEAL = "#00706b"


def sheet(title, description):
    fig = plt.figure(figsize=(12, 7))
    fig.text(0.07, 0.9, title, size=20, color=NAVY, weight="bold")
    fig.text(0.07, 0.845, description, size=11, color=NAVY)
    fig.text(
        0.07,
        0.05,
        "OPENWELD   /   ARC ONE      •      REV A      •      REVIEW ONLY      •      NO FABRICATION RELEASE",
        size=10,
        color="#a2481e",
        weight="bold",
    )
    return fig


def hood_sheet(path):
    fig = sheet(
        "S07    /    Scanner hood",
        "Inside face   •   Dimensions in mm   •   Local datum at lower left   •   Open at both ends",
    )
    ax = fig.add_axes([0.07, 0.15, 0.43, 0.63])
    ax.set_aspect("equal")
    ax.set_xlim(-4, 127)
    ax.set_ylim(-4, 122)
    ax.add_patch(Rectangle((0, 0), 123, 118, fc="#e9f2f6", ec=NAVY))
    for x in (0, 121):
        ax.add_patch(Rectangle((x, 0), 2, 118, color=TEAL))
    holes = []
    for lead in (30, 60):
        s = cq.importers.importStep(str(OUT / f"S07-hood-{lead}.step")).val()
        x0, y0, z0, x1, y1, z1 = bounds(s)
        if max(abs(x1 - x0 - 123), abs(y1 - y0 - 118), abs(z1 - z0 - 43)) > 1e-4:
            raise ValueError("S07 blank mismatch")
        if len([f for f in s.Faces() if f.geomType() == "CYLINDER"]) != 6:
            raise ValueError("boss count")
        for a, b in sensor_bores(lead):
            x, y = round(a - x0, 3), round(b - y0, 3)
            if lead == 30:
                holes.append((x, y))
                ax.add_patch(Circle((x, y), 4, ec=TEAL, fill=False, ls="--"))
                ax.add_patch(Circle((x, y), 2.75, ec=NAVY, fc="white"))
                ax.plot(x, y, marker="+", color=NAVY)
            elif (x, y) not in holes:
                raise ValueError("variant changed")
    ax.set_xticks([0, 9.5, 109.5, 123])
    ax.set_yticks([0, 20.5, 92, 118])
    ax.grid(color="#b9c9d0", alpha=0.7)
    ax.spines[:].set_visible(False)
    for j, (label, desc) in enumerate(
        [
            (
                "Front and side walls",
                "123 × 118 × 43 outside. Front thickness 2.\nTwo 2 mm returns project 41 behind the front.\nThe inner opening is 119 wide.",
            ),
            (
                "Three shared sensor bores",
                "Ø5.5 through each Ø8 × 2 internal boss.\nBore centres from the local datum are\n(9.5, 20.5), (109.5, 20.5) and (109.5, 92).",
            ),
            (
                "Check before detailing",
                "The 30 and 60 mm studies translate the same hood.\nVerify bearing faces, fastener length and side gaps.\nMaterial, finish and tolerances remain open.\nCheck optical cone, cable bend, vibration and heat.",
            ),
        ]
    ):
        y = 0.745 - 0.204 * j
        fig.text(0.535, y, label, size=13, color=TEAL, weight="bold")
        fig.text(0.535, y - 0.03, desc, va="top", linespacing=1.5, size=11, color=NAVY)
    fig.savefig(path)
    plt.close(fig)


def cables(path):
    fig = sheet(
        "B22    /    Signal harness",
        "OW-SIM synthetic source to OW-LAT recorder only   •   Both PCB headers viewed from the component side",
    )
    for j in range(5):
        connector = f"J{j + 3}"
        rows = [r for r in harness() if r[1].startswith(connector + ".")]
        x = 0.07 + 0.18 * j
        fig.text(x, 0.76, connector + " → " + connector, weight="bold", size=14, color=TEAL)
        for i, (_, src, name, dst, gp, _) in enumerate(rows):
            if src != dst:
                raise ValueError("pin mismatch")
            y = 0.695 - 0.069 * i
            fig.text(x, y, str(i + 1), weight="bold", color=NAVY)
            fig.text(x + 0.02, y, name, color=NAVY)
            if gp:
                fig.text(x + 0.09, y, "GP" + gp, color=TEAL)
            fig.text(x + 0.137, y, str(i + 1), weight="bold", color=NAVY)
            fig.add_artist(
                plt.Line2D(
                    [x, x + 0.147], [y - 0.015, y - 0.015], transform=fig.transFigure, color="#9eb6bd"
                )
            )
    fig.text(0.07, 0.315, "Continuity review", color=TEAL, size=14, weight="bold")
    fig.text(
        0.07,
        0.27,
        "Three 5-way and two 3-way bundles. Pin 1 is the square pad. J7 carries Gray bit 4 before bit 3.",
        size=11,
        color=NAVY,
    )
    fig.text(
        0.07,
        0.22,
        "Check every detached cable end to end and for cross-connections. Verify all returns and all board orientations.",
        size=11,
        color=NAVY,
    )
    fig.text(
        0.07,
        0.17,
        "Logic only. No power conductors. Exclude all other sources. Connector type, length, retention and loading are open.",
        size=11,
        color=NAVY,
    )
    fig.savefig(path)
    plt.close(fig)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        s, b = Path(d) / "S07.pdf", Path(d) / "B22.pdf"
        hood_sheet(s)
        cables(b)
        subprocess.run(["pdfunite", s, OUT / "B20.pdf", b, OUT / "review.pdf"], check=True)
