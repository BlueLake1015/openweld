"""Generate vendor review schedules. Missing measurements remain open."""

import json
import subprocess
import tempfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from tools.pilot_cabinet import HW, read, render, write

OUT = HW / "cell"


def cost(items):
    totals = defaultdict(Decimal)
    missing = []
    for r in items:
        if not r["net_eur_each"]:
            missing.append(r["id"])
        else:
            amount = Decimal(r["net_eur_each"])
            if not amount.is_finite() or amount <= 0:
                raise ValueError(r["id"])
            totals[r["scope"]] += amount * int(r["qty"])
    return {
        "currency": "EUR excluding VAT",
        "priced_lines": len(items) - len(missing),
        "unpriced_ids": missing,
        "priced_subtotals": {k: str(v) for k, v in totals.items()},
        "partial_sum": str(sum(totals.values())),
        "total": None if missing else str(sum(totals.values())),
    }


def power(rows):
    rails = {}
    for r in rows:
        rec = rails.setdefault(r["rail"], {"known_A": 0.0, "known_W": 0.0, "unknown": []})
        if not r["amps_each"] or not r["volts"]:
            rec["unknown"].append(r["load"])
        else:
            amps = int(r["qty"]) * float(r["amps_each"])
            rec["known_A"] += amps
            rec["known_W"] += amps * float(r["volts"])
    return rails


def boards():
    lines = []
    for name in ("OW-RX4", "OW-SUP", "OW-ISO", "OW-PD2", "OW-LAT", "OW-EA4", "OW-SIM"):
        folder = OUT / name if name != "OW-ISO" else HW / "pilot/outputs"
        grouped = defaultdict(list)
        for p in read(folder / "parts.csv"):
            grouped[p["value"], p["footprint"]].append(p["ref"])
        for (val, foot), refs in grouped.items():
            skip = "DNP" in val
            pn = {"DMG2302UK": "DMG2302UK-7", "ISO1430DWR": "ISO1430DWR", "AQY212EH": "AQY212EH"}.get(
                val, ""
            )
            count = {"OW-PD2": 4, "OW-RX4": 2}.get(name, 1)
            if name in ("OW-PD2", "OW-LAT", "OW-EA4", "OW-SIM"):
                pn = {
                    "THVD1450DR": "THVD1450DR",
                    "AO3401A": "AO3401A",
                    "TLV1701AIDBVR": "TLV1701AIDBVR",
                    "4k7": "RC0805FR-074K7L",
                    "1k8": "RC0805FR-071K8L",
                    "100R": "RC0805FR-07100RL",
                    "680R": "RC0805FR-07680RL",
                    "47k": "RC0805FR-0747KL",
                    "1k": "RC0805FR-071KL",
                    "100n": "CL21B104KBCNNNC",
                }.get(val, "")
            lines.append(
                [
                    name if count == 1 else f"{name} x{count}",
                    " ".join(refs),
                    val,
                    foot,
                    pn,
                    count * len(refs),
                    0 if skip else count * len(refs),
                    "DNP" if skip else "REVIEW",
                ]
            )
    for row in read(next((HW / "electrical/upstream/io/taktflow-io-breakout/fab").glob("*bom.csv"))):
        n = int(row["Quantity"]) * 2
        lines.append(
            [
                "FB1-FB2",
                row["Designator"],
                row["Comment"],
                row["Footprint"],
                "LCSC " + row["LCSC Part #"],
                n,
                n,
                "UPSTREAM",
            ]
        )
    return lines


def sheets():
    motion = []
    enc = []
    for i, axis in enumerate(("X", "Y1", "Y2", "Z")):
        for j, key in enumerate(("STEP-", "STEP+", "DIR-", "DIR+")):
            motion.append(
                (f"CNC1 TB3.{6 * i + 2 + j}", f"CH{i} {key}", f"{axis} drive interface", "HOLD")
            )
        for pin, name in [(1, "QA"), (2, "/QA"), (4, "QB"), (5, "/QB")]:
            enc.append(
                (f"ENC-{axis}", f"{name}{i}", f"CNC1 TB{1 + i // 3}.{8 * (i % 3) + pin}", "REVIEW")
            )
    bench = []
    for i, key in enumerate(("XA", "XB", "YA", "YB")):
        bench.extend(
            [
                (f"Fixture {key} B / A", f"Differential {key}", f"RX4 J{i + 1}.1 / .2", "BENCH"),
                (f"RX4 J{i + 5}.1", f"Logic {key}", f"CAP1 GP{2 + i}", "BENCH"),
            ]
        )
    bench.extend(
        [
            ("Logic supply", "3.3 V / LGND", "RX4 J9.1 / .2", "BENCH"),
            ("Field supply", "5 V / FGND", "RX4 J10.1 / .2", "BENCH"),
            ("Strobe / gate", "Conditioner open", "CAP1 GP6 / GP7", "HOLD"),
        ]
    )
    groups = [
        (
            "Motion assignment",
            "Mesa 7I95T TB3 references only. No direct drive connection approved. Verify voltage levels and timing.",
            motion,
        ),
        (
            "Encoder assignment",
            "See OW-FB4 for proposed index, dedicated supply, return and shield mapping. No release.",
            enc,
        ),
        (
            "Independent recorder",
            "Separate test fixture. No tap on the Mesa input. Review field common, return path, cable loading and termination.",
            bench,
        ),
        (
            "Process and data",
            "Functional exchange only. The process bus and ordinary controller carry no independent safety authority.",
            [
                ("IPC1 motion NIC", "HostMot2", "CNC1 7I95T", "REVIEW"),
                ("IPC1 sensor NIC", "GigE", "S1 profiler", "REVIEW"),
                ("SYNC1", "Exposure ID", "IPC1 acquisition", "OPEN"),
                ("PLC1", "PROFINET", "IF1 / PS1", "HOLD"),
                ("PLC1 status", "40 byte export", "IPC1 review", "REVIEW"),
                ("SR1 status", "Auxiliary copy", "FB1 / FB2", "OPEN"),
                ("Controller abort", "Request only", "Stop integration", "HOLD"),
                ("OW-SUP J5", "Open links", "No connection", "BLOCKED"),
            ],
        ),
        (
            "Protection interfaces",
            "Functional allocation only. No safety controller program, circuit ratings or installation wiring released.",
            [
                ("Emergency devices", "Emergency stop", "SR1 and final stages", "HOLD"),
                ("Interlocked access", "Guard status", "SR1 and lock logic", "HOLD"),
                ("Vertical load", "Retention feedback", "Independent restraint", "HOLD"),
                ("Weld permission", "OEM stop path", "PS1 equipment", "HOLD"),
                ("Laser inhibit", "OEM verification", "S1 equipment", "HOLD"),
                ("Extractor", "Proven flow", "Process interlock", "HOLD"),
                ("Collision device", "Trip", "Motion and process", "HOLD"),
                ("Reset station", "Manual reset", "Restart interlock", "HOLD"),
                ("Final devices", "State feedback", "SR1 monitoring", "HOLD"),
            ],
        ),
        (
            "Energy domains",
            "System boundary review. Branch protection, neutral, fault current, cable sizes, PE and EMC details depend on site data.",
            [
                ("Incoming service", "Site disconnect", "Electrical review", "HOLD"),
                ("Bonding system", "PE continuity", "Exposed conductive parts", "HOLD"),
                ("Process branch", "PS1 and cooler", "Welder supply", "HOLD"),
                ("Motion branch", "Drive supplies", "Four drives and Z hold", "HOLD"),
                ("Auxiliary branch", "24 V DC", "Control and field loads", "HOLD"),
                ("Logic branch", "5 V DC", "CNC1 and encoders", "HOLD"),
                ("Extraction branch", "Run-on policy", "EX1 and flow proof", "HOLD"),
                ("Measurement bench", "Separate supplies", "Inert fixtures only", "BENCH"),
            ],
        ),
    ]
    groups.extend(
        [
            (
                "Control and host supply allocation",
                "AUX1 excludes the PC. Provisional branches only. Return topology, mains service, derating and protection remain open.",
                [
                    ("AUX1 / 120 W", "24 V / 12 W nominal", "S1 measurement", "HOLD"),
                    ("AUX1 / 120 W", "24 V / 36 W allowance", "PLC1 + expansion", "HOLD"),
                    ("AUX1 / 120 W", "24 V / 0.48 W typical", "Home contacts", "HOLD"),
                    ("AUX1 / 120 W", "Unknown demand", "Field devices", "HOLD"),
                    ("Safety branch TBD", "Unknown demand", "SR1 + final elements", "HOLD"),
                    ("IPCPS / 150 W", "24 V / 95.2 W study", "IPC1 only", "HOLD"),
                    ("AUX1", "Shared supply rejected", "IPC1", "BLOCKED"),
                    ("AUX2", "5 V / 2.5 W max", "CNC1 board only", "HOLD"),
                    ("AUX2", "5 V / 4 W typical", "ENC1 through ENC4", "HOLD"),
                ],
            ),
            (
                "Independent bench instruments",
                "Two distinct tests. SIM replaces all RX4 and tag sources at LAT. EA4 has no logic connection to LAT, SIM or the machine.",
                [
                    *[
                        (f"OW-SIM J{i}", f"B22-{i} pin for pin", f"OW-LAT J{i}", "BENCH")
                        for i in range(3, 8)
                    ],
                    *[
                        (f"Simulated {axis} E-", "Test input only", f"OW-EA4 J{i}", "BENCH")
                        for i, axis in enumerate(("X", "Y1", "Y2", "Z"), 1)
                    ],
                    ("OW-EA4 J5 to J8", "5 V scope points", "Test instrument", "BENCH"),
                    ("Separate test source", "5 V and return", "OW-EA4 J9", "BENCH"),
                    ("OW-FB4 XT1 to XT4", "Parked alarms", "No connection", "BLOCKED"),
                ],
            ),
        ]
    )
    return groups


def main():
    import cairosvg

    items = read(OUT / "equipment.csv")
    report = {"review_only": True, "pricing": cost(items), "loads": power(read(OUT / "power.csv"))}
    (OUT / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    write(
        OUT / "board-bom.csv",
        [
            "board",
            "reference",
            "description",
            "footprint",
            "part_or_supplier_id",
            "positions",
            "fit_quantity",
            "status",
        ],
        boards(),
    )
    groups = sheets()
    rows = []
    with tempfile.TemporaryDirectory() as d:
        pdf = []
        for i, page in enumerate(groups, 1):
            svg = (
                render(i, page, len(groups))
                .replace("Duet 3 6HC v1.02", "Mesa 7I95T v1.1")
                .replace("OW-MON A", "OW-SUP A")
                .replace("OW-ISO A", "OW-RX4 A")
                .replace("EC-", "LC-")
                .replace("CONCEPT A", "REFERENCE C")
            )
            pdf.append(Path(d) / f"{i}.pdf")
            cairosvg.svg2pdf(bytestring=svg.encode(), write_to=str(pdf[-1]))
            rows.extend([[f"LC-{i:02}", f"W{i}{j:02}", *row] for j, row in enumerate(page[2], 1)])
        subprocess.run(["pdfunite", *pdf, OUT / "interfaces.pdf"], check=True)
    write(OUT / "interfaces.csv", ["sheet", "wire", "from", "function", "to", "status"], rows)


if __name__ == "__main__":
    main()
