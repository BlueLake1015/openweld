"""Generate Batch 23 engineering review sheets from the public study records only."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle

from tools.field_trial import OUT
from tools.pilot_cabinet import ROOT, read

INK = "#143343"
TEAL = "#006d65"
RED = "#a53c19"
LIGHT = "#e4f2ee"


def sheet(n, title, note, source):
    f = plt.figure(figsize=(11.69, 8.27))
    f.text(
        0.055,
        0.923,
        "OPENWELD     /     ARC ONE      +      SUPPLIER REVIEW",
        size=11,
        color=TEAL,
        weight="bold",
    )
    f.text(
        0.945,
        0.923,
        f"BATCH 23      /      {n:02}   OF   04",
        size=11,
        ha="right",
        color=TEAL,
        weight="bold",
    )
    f.text(0.055, 0.851, title, size=22, color=INK, weight="bold")
    f.text(0.055, 0.806, note, size=11, color=INK)
    f.text(0.055, 0.087, source, color=INK, size=9)
    f.text(
        0.055,
        0.045,
        "ENGINEERING HOLD     /     SIMULATION AND ENVELOPES ONLY     /     NO FABRICATION OR MACHINE RELEASE",
        color=RED,
        size=9,
        weight="bold",
    )
    return f


def notes(f, items):
    for i, (label, body) in enumerate(items):
        y = 0.721 - i * 0.15
        f.text(0.566, y, label, size=12, color=TEAL, weight="bold")
        f.text(
            0.566, y - 0.017, textwrap.fill(body, 49), size=10.4, color=INK, va="top", linespacing=1.38
        )


def save(pdf, fig):
    pdf.savefig(fig)
    plt.close(fig)


def generate(target):
    with PdfPages(
        target, metadata={"Title": "OpenWeld • Batch 23 supplier review", "CreationDate": None}
    ) as pdf:
        f = sheet(
            1,
            "Scanner timing   /   LLT3000-25/BL",
            "Five exposures per station. The limiting rate depends on how many matrix rows the sensor evaluates.",
            "Micro-Epsilon scanCONTROL 30xx manual, pp. 63–64    •    matrix.csv, controller.csv, drift.csv",
        )
        ax = f.add_axes([0.104, 0.244, 0.391, 0.439])
        rows = read(OUT / "matrix.csv")[:8:2]
        hz = [int(r["matrix_Hz"]) for r in rows]
        ax.barh(range(4), hz, color=[INK, INK, TEAL, TEAL], height=0.56)
        ax.set_yticks(range(4), [r["evaluated_rows"] for r in rows])
        ax.set(
            xlim=(0, 1600),
            ylim=(-0.65, 3.8),
            xlabel="Maximum matrix rate (profiles / s)",
            ylabel="Evaluated rows",
        )
        for i, v in enumerate(hz):
            ax.text(526 if v == 447 else v + 22, i, str(v), color=INK, va="center", weight="bold")
        for x, color in [(250, TEAL), (500, RED)]:
            ax.axvline(x, color=color, ls="--", lw=1.4)
            ax.text(x, 3.88, str(x), color=color, ha="center", weight="bold")
        ax.spines[["right", "top"]].set_visible(False)
        notes(
            f,
            [
                (
                    "500 Hz   /   previous study",
                    "Full height requires 2,966 µs per image. A 2 ms repeat misses this bound by 966 µs. A smaller field needs optical verification.",
                ),
                (
                    "250 Hz   /   new comparison",
                    "Four milliseconds gives 1,034 µs of row timing margin. Five exposures span 16 ms. Payload is 32.768 Mbit/s during a burst before overhead.",
                ),
                (
                    "Simulated replay",
                    "950 exposure records matched. Four normal and jitter runs completed. Sixteen injected failures latched. The recorder used quiet strobe intervals.",
                ),
                (
                    "Unresolved timing",
                    "All 100 drifting schedules hit the ambiguity guard. Obtain timebase evidence, actual row count, firmware and SDK conversion results.",
                ),
            ],
        )
        save(pdf, f)
        f = sheet(
            2,
            "Torch coupling   /   fixed interfaces",
            "Head-local axial section in millimetres. Orange hatching marks unallocated space. The torch remains provisional.",
            "Fronius iWave Robotics, system configurations and technical data    •    cad/arc_one/coupling/envelopes.csv",
        )
        ax = f.add_axes([0.072, 0.19, 0.427, 0.54])
        for i, r in enumerate(read(ROOT / "cad/arc_one/coupling/envelopes.csv")):
            y = 2 - i
            left = 340 + int(r["gap_torch_mm"])
            size = int(r["length_mm"])
            half = int(r["OD_mm"]) / 350
            ax.add_patch(Rectangle((340, y - 0.32), 90, 0.64, ec=RED, fc="#fff2e6", hatch="///"))
            ax.add_patch(Rectangle((left, y - half), size, 2 * half, ec=TEAL, fc=LIGHT))
            ax.text(
                left + size / 2,
                y,
                f"Ø{r['OD_mm']} × {size}",
                color=TEAL,
                ha="center",
                va="center",
                weight="bold",
            )
            ax.text(
                340,
                y + 0.4,
                ["PAP reference", "Flange fixed", "Torch fixed"][i],
                color=INK,
                weight="bold",
            )
            if i:
                ax.text(
                    355 if i == 1 else 415,
                    y,
                    "30",
                    ha="center",
                    va="center",
                    color=RED,
                    weight="bold",
                    bbox={"fc": "white", "ec": "none"},
                )
        ax.set(
            xlim=(334, 436),
            ylim=(-0.54, 2.7),
            xticks=[340, 370, 400, 430],
            yticks=[],
            xlabel="Head-local Y (mm)",
        )
        ax.spines[["left", "right", "top"]].set_visible(False)
        notes(
            f,
            [
                (
                    "PAP reference",
                    "The 115 × 90 mm provisional envelope fills the model. The intended PAP robot attachment has no confirmed match on this gantry.",
                ),
                (
                    "Conventional option",
                    "CrashBox /i body Ø90, Ø110 with bellows. Length 60 mm. At 1,200 g it adds 200 g over the PAP family before holders.",
                ),
                (
                    "Missing 30 mm",
                    "Both alternatives leave the same axial difference. Do not infer a spacer dimension. The index disc, hosepack and tool datum remain unknown.",
                ),
                (
                    "Supplier request",
                    "Obtain a matched torch, holder, coupling, insulated mounting, connector models and load data. Exclude 44,0350,8686 for the straight 450i.",
                ),
            ],
        )
        save(pdf, f)
        f = sheet(
            3,
            "Controller bay   /   1214C G2 option",
            "An alternate CPU requires project migration and separate approval. This drawing shows only the front projection.",
            "Siemens S7-1200 G2 system manual A5E52923928-AA, installation and A.5    •    plc.json",
        )
        info = json.loads((OUT / "plc.json").read_text())
        w, h, _ = info["reserved_WHD_mm"]
        a, b, _ = info["cpu_WHD_mm"]
        ax = f.add_axes([0.087, 0.23, 0.427, 0.46])
        for x, y, face, edge in [
            (w, h, "#f1f5f6", INK),
            (a + 50, b + 50, LIGHT, TEAL),
            (a, b, INK, INK),
        ]:
            ax.add_patch(Rectangle(((w - x) / 2, (h - y) / 2), x, y, fc=face, ec=edge, lw=1.5))
        ax.text(w / 2, h / 2, "CPU\n80 × 125", ha="center", va="center", color="white", weight="bold")
        ax.text(w / 2, h - 17, "25 mm", ha="center", va="center", color=TEAL)
        ax.set(
            xlim=(-2, w + 2),
            ylim=(-2, h + 2),
            xticks=[0, 70, 200, 270],
            yticks=[0, 30, 155, 185],
            aspect="equal",
            xlabel="Width (mm)",
            ylabel="Height (mm)",
        )
        ax.spines[["right", "top"]].set_visible(False)
        notes(
            f,
            [
                (
                    "Lifecycle review",
                    "6ES7214-1AG40-0XB0 remains the historical CPU. Compare 6ES7214-1AH50-0XB0 separately and reconcile all channels and addresses.",
                ),
                (
                    "Space remaining",
                    "After the CPU and cooling allowance the bay has 140 mm width, 10 mm height and 65 mm depth left in total. Check wiring, rail and extensions.",
                ),
                (
                    "24 V study",
                    "Known loads change from 48.48 W to 36.48 W in the alternate scenario. Unknown loads, service, protection and thermal design remain open.",
                ),
                (
                    "Configuration evidence",
                    "Obtain the TIA project, CPU export, exact GSDML, selected modules and independently recorded states. A 40-byte block alone is insufficient.",
                ),
            ],
        )
        save(pdf, f)
        f = sheet(
            4,
            "Evidence checklist   /   phases 142–150",
            "Use the blank intake outside the checkout. Identify the equipment revision and the responsible reviewer in each return.",
            "Source records    •    phases.csv, blank/request.json, blank/independent.csv, blank/quotes.csv",
        )
        for i, r in enumerate(read(OUT / "phases.csv")):
            y = 0.756 - 0.070 * i
            if i % 2 == 0:
                f.add_artist(
                    Rectangle(
                        (0.05, y - 0.048),
                        0.9,
                        0.069,
                        transform=f.transFigure,
                        fc="#eff5f5",
                        ec="none",
                        zorder=-1,
                    )
                )
            f.text(0.062, y, r["phase"], va="top", color=TEAL, weight="bold", size=10)
            f.text(0.112, y, r["topic"], va="top", color=INK, weight="bold", size=10)
            f.text(0.338, y, textwrap.fill(r["required_evidence"], 79), va="top", size=9.35, color=INK)
            f.text(0.938, y, "HOLD", va="top", ha="right", size=9.5, color=RED, weight="bold")
        save(pdf, f)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdf", type=Path, default=OUT / "review.pdf")
    generate(p.parse_args().pdf)
