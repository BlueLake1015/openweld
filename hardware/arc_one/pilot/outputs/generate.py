"""Generate OW-ISO A schematic, footprint libraries and routed board for review."""

# SPDX-License-Identifier: Apache-2.0
import csv
from itertools import pairwise
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).parent


def uid(s):
    return str(uuid5(NAMESPACE_URL, "openweld/isolated/A/" + s))


# Local X/Y in mm as viewed from the component side, in physical pin order.
footprints = {
    "Header4": [(0, 0), (0, 2.54), (0, 5.08), (0, 7.62)],
    "Header2": [(0, 0), (0, 2.54)],
    "DIP4": [(0, 0), (0, 2.54), (7.62, 2.54), (7.62, 0)],
    "SOT23": [(-0.95, 1), (0.95, 1), (0, -1)],
    "Axial": [(0, 0), (10.16, 0)],
    "Film": [(0, 0), (0, 7.62)],
}
# Symbol pin names. Pin order follows the corresponding footprint.
symbols = {
    "Header4": ["3V3", "REQ_A", "REQ_B", "GND"],
    "Header2": ["OUT_1", "OUT_2"],
    "DIP4": ["LED+", "LED-", "SW_B", "SW_A"],
    "SOT23": ["G", "S", "D"],
    "Axial": ["1", "2"],
    "Film": ["1", "2"],
}
# Each item gives the reference, value, footprint, PCB position, schematic grid and net names.
parts = [
    ("J1", "3V3 FIXTURE", "Header4", 90, 60, 24, 24, ["V33", "REQ_A", "REQ_B", "GND"]),
    ("C1", "100n", "Film", 84, 60, 24, 42, ["V33", "GND"]),
]
for i, ch in enumerate("AB"):
    y = 50 + 24 * i
    sy = 24 + 30 * i
    other = "BA"[i]
    req = "REQ_" + ch
    gate = "GATE_" + ch
    sink = "SINK_" + ch
    anode = "ANODE_" + ch
    parts.extend(
        [
            (f"R{1 + i * 3}", "47k", "Axial", 99, y + 13, 45, sy + 13, [req, "GND"]),
            (f"R{2 + i * 3}", "4k7", "Axial", 99, y + 7, 45, sy, [req, gate]),
            (f"R{3 + i * 3}", "270R", "Axial", 110, y, 71, sy, ["V33", anode]),
            (f"Q{1 + i}", "DMG2302UK", "SOT23", 118, y + 6, 71, sy + 13, [gate, "GND", sink]),
            (f"Q{3 + i}", "DMG2302UK", "SOT23", 111, y + 9, 57, sy + 13, ["REQ_" + other, "GND", gate]),
            (f"U{1 + i}", "AQY212EH", "DIP4", 126, y, 88, sy, [anode, sink, ch + "2", ch + "1"]),
            (f"J{2 + i}", "TEST " + ch, "Header2", 149, y, 105, sy, [ch + "1", ch + "2"]),
        ]
    )


def font(size=1.27):
    return f"(effects (font (size {size} {size})))"


# Schematic positions are multiples of 2.54 mm relative to the symbol origin.
pins = {
    "Header4": [(-3, i, 0) for i in range(4)],
    "Header2": [(-3, 0, 0), (-3, 4, 0)],
    "DIP4": [(-8, -2, 0), (-8, 2, 0), (8, 2, 180), (8, -2, 180)],
    "SOT23": [(-4, 0, 0), (0, 3, 90), (0, -3, 270)],
    "Axial": [(-3, 0, 0), (3, 0, 180)],
    "Pull": [(0, -3, 270), (0, 3, 90)],
    "Film": [(0, -3, 270), (0, 3, 90)],
}
symbols["Pull"] = symbols["Axial"]


def mm(v):
    return round(v * 2.54, 4)


def pt(x, y):
    return f"{mm(x)} {mm(y)}"


def symbol(kind):
    def line(*points):
        p = " ".join(f"(xy {pt(x, -y)})" for x, y in points)
        return f"(polyline (pts {p}) (stroke (width 0.254) (type default)) (fill (type none)))"

    def rect(l, t, r, b):
        return f"(rectangle (start {pt(l, -t)}) (end {pt(r, -b)}) (stroke (width 0.254) (type default)) (fill (type background)))"

    shapes = {
        "DIP4": [rect(-5, -4, 5, 4), line((0, -3.6), (0, 3.6))],
        "SOT23": [
            line((-2, 0), (-1.3, 0)),
            line((-1.3, -1.2), (-1.3, 1.2)),
            line((0, -1), (-0.8, -1)),
            line((-0.8, 1), (0, 1)),
            line((-0.8, -1.34), (-0.8, -0.66)),
            line((-0.8, -0.34), (-0.8, 0.34)),
            line((-0.8, 0.66), (-0.8, 1.34)),
            line((-0.8, 0), (0, 0), (0, 1)),
            line((-0.5, -0.22), (-0.8, 0), (-0.5, 0.22)),
        ],
        "Header4": [rect(-2, -0.55, 2, 3.55)],
        "Header2": [rect(-2, -0.6, 2, 4.6)],
        "Axial": [rect(-2, -0.45, 2, 0.45)],
        "Pull": [rect(-0.45, -2, 0.45, 2)],
        "Film": [
            line((-1.4, -0.23), (1.4, -0.23)),
            line((-1.4, 0.23), (1.4, 0.23)),
            line((0, -2), (0, -0.23)),
            line((0, 2), (0, 0.23)),
        ],
    }
    length = {"SOT23": [2, 2, 2], "DIP4": [3] * 4}.get(kind, [1] * len(pins[kind]))
    label = kind in ("Header2", "Header4", "DIP4")
    spec = [
        f'(symbol "{kind}" (pin_names (offset 1.27) {"" if label else "hide"}) (in_bom yes) (on_board yes)',
        f'(property "Reference" "X" (at 0 6.35 0) {font()}) (property "Value" "{kind}" (at 0 3.81 0) {font()})',
        f'(symbol "{kind}_1_1"',
        *shapes[kind],
    ]
    for i, ((x, y, angle), n) in enumerate(zip(pins[kind], symbols[kind], strict=True)):
        spec.append(
            f'(pin passive line (at {pt(x, -y)} {angle}) (length {mm(length[i])}) (name "{n}" {font(1)}) (number "{i + 1}" {font(0.85)}))'
        )
    return "\n".join(spec + ["))"])


def sch():
    sheet = uid("sheet")
    lib = [symbol(name) for name in symbols]
    (ROOT / "OWI.kicad_sym").write_text(
        "\n".join(["(kicad_symbol_lib (version 20230121) (generator kicad_symbol_editor)", *lib, ")"])
        + "\n"
    )
    body = [
        f'(kicad_sch (version 20230121) (generator eeschema) (uuid {sheet}) (paper "A4")',
        '(title_block (title "OpenWeld | OW-ISO A") (rev "Bench review"))',
        "(lib_symbols",
        *(s.replace('(symbol "', '(symbol "OWI:', 1) for s in lib),
        ")",
    ]

    def mark():
        return uid(f"s{len(body)}")

    def wire(*points):
        for a, b in pairwise(points):
            body.append(
                f"(wire (pts (xy {pt(*a)}) (xy {pt(*b)})) (stroke (width 0) (type default)) (uuid {mark()}))"
            )

    def label(n, x, y):
        body.append(
            f'(label "{n}" (at {pt(x, y)} 0) (effects (font (size 1.12 1.12)) (justify left bottom)) (uuid {mark()}))'
        )

    def junction(x, y):
        body.append(f"(junction (at {pt(x, y)}) (diameter 0) (color 0 0 0 0) (uuid {mark()}))")

    def place(ref, x, y, dx=0, dy=-2):
        _, val, foot, *_ = next(r for r in parts if r[0] == ref)
        kind = "Pull" if ref in ("R1", "R4") else foot
        body.append(
            f'(symbol (lib_id "OWI:{kind}") (at {pt(x, y)} 0) (unit 1) (in_bom yes) (on_board yes) (uuid {uid(ref)})'
        )
        for i, (k, v) in enumerate([("Reference", ref), ("Value", val), ("Footprint", "OWI:" + foot)]):
            fx = font() if i < 2 else "(effects (font (size 1 1)) hide)"
            body.append(f'(property "{k}" "{v}" (at {pt(x + dx, y + dy + i * 0.8)} 0) {fx})')
        for i in range(len(pins[kind])):
            body.append(f'(pin "{i + 1}" (uuid {uid(ref + str(i))}))')
        body.append(f'(instances (project "OW-ISO" (path "/{sheet}" (reference "{ref}") (unit 1)))))')

    place("J1", 21, 22)
    for i, n in enumerate(parts[0][-1]):
        wire((12, 22 + i), (18, 22 + i))
        label(n, 12, 22 + i)
    place("C1", 18, 38, 3, 0)
    for i, n in [(-3, "V33"), (3, "GND")]:
        wire((13, 38 + i), (18, 38 + i))
        label(n, 13, 38 + i)
    for i, ch in enumerate("AB"):
        y = 23 + 25 * i
        place(f"R{1 + i * 3}", 40, y + 5, -2, 0)
        place(f"R{2 + i * 3}", 48, y)
        place(f"R{3 + i * 3}", 66, y - 8)
        place(f"Q{i + 3}", 55, y + 6, 3, -0.6)
        place(f"Q{i + 1}", 66, y, 3.2, 0)
        place(f"U{i + 1}", 85, y - 6, 0, -6)
        place(f"J{i + 2}", 105, y - 8)
        wire((33, y), (40, y), (45, y))
        label("REQ_" + ch, 33, y)
        junction(40, y)
        wire((40, y), (40, y + 2))
        wire((51, y), (55, y), (62, y))
        label("GATE_" + ch, 56, y)
        junction(55, y)
        wire((55, y), (55, y + 3))
        wire((45, y + 6), (51, y + 6))
        label("REQ_" + "BA"[i], 45, y + 6)
        wire((40, y + 8), (40, y + 10), (55, y + 10), (66, y + 10), (66, y + 3))
        wire((55, y + 9), (55, y + 10))
        junction(55, y + 10)
        label("GND", 41, y + 10)
        wire((58, y - 8), (63, y - 8))
        label("V33", 58, y - 8)
        wire((69, y - 8), (77, y - 8))
        label("ANODE_" + ch, 70, y - 8)
        wire((66, y - 3), (66, y - 4), (77, y - 4))
        label("SINK_" + ch, 70, y - 4)
        for k in (0, 1):
            wire((93, y - 8 + 4 * k), (102, y - 8 + 4 * k))
            label(ch + str(k + 1), 95, y - 8 + 4 * k)
    for i, (x, y, msg) in enumerate(
        [
            (22, 17, "OW-ISO    /    Two isolated bench outputs     •     A"),
            (
                22,
                22,
                "3.3 V fixture logic only. Each output is a floating pair for a separate resistive test load.",
            ),
            (
                22,
                27,
                "A high inhibits B via Q4. B high inhibits A via Q3. No safety function or welding connection.",
            ),
            (22, 42, "01    Fixture"),
            (82, 40, "02    Request A"),
            (82, 105, "03    Request B"),
            (22, 161, "Steady-state review"),
            (22, 169, "00   Both off      10   A only      01   B only      11   Both inhibited"),
            (
                22,
                175,
                "A shorted switch, an absent interlock or a stuck request can defeat this behavior.",
            ),
        ]
    ):
        size = 2.3 if i == 0 else (1.45 if i in (1, 2, 7, 8) else 1.8)
        body.append(
            f'(text "{msg}" (at {x} {y} 0) (effects (font (size {size} {size})) (justify left bottom)) (uuid {mark()}))'
        )
    (ROOT / "OW-ISO.kicad_sch").write_text(
        "\n".join(body + ['(sheet_instances (path "/" (page "1"))) )']) + "\n"
    )


def pcb():
    target = ROOT / "OWI.pretty"
    target.mkdir(exist_ok=True)
    codes = {n: i + 1 for i, n in enumerate(sorted({n for *_, pins in parts for n in pins}))}
    out = [
        "(kicad_pcb (version 20211014) (generator pcbnew)",
        "(general (thickness 1.6))",
        '(paper "A4")',
        '(layers (0 "F.Cu" signal) (31 "B.Cu" signal) (35 "F.Paste" user "f.paste") (36 "B.SilkS" user "b.silkscreen") (37 "F.SilkS" user "f.silkscreen") (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user) (49 "F.Fab" user))',
        '(gr_rect (start 79 39) (end 158 93) (layer "Edge.Cuts") (width .1) (fill none))',
    ]
    for net, idx in codes.items():
        out.append(f'(net {idx} "/{net}")')

    def text(t, x, y, size=0.85):
        out.append(
            f'(gr_text "{t}" (at {x} {y}) (layer "F.SilkS") (effects (font (size {size} {size}) (thickness .15))))'
        )

    for ref, value, kind, x, y, _, _, nets in parts:
        smd = kind == "SOT23"
        attr = "smd" if smd else "through_hole"
        fp = [f'(footprint "OWI:{kind}" (layer "F.Cu") (at {x} {y}) (attr {attr}) (path "/{uid(ref)}")']
        fx, fy = {"Axial": (5.08, -1.85), "DIP4": (3.81, -2.6), "SOT23": (0, -2.5)}.get(kind, (0, -2.5))
        fp.extend(
            [
                f'(fp_text reference "{ref}" (at {fx} {fy}) (layer "F.SilkS") {font(0.8)})',
                f'(fp_text value "{value}" (at 0 0) (layer "F.Fab") hide {font(0.8)})',
            ]
        )
        lib = [f'(footprint "{kind}" (version 20211014) (generator pcbnew) (layer "F.Cu") (attr {attr})']
        for k, ((u, v), n) in enumerate(zip(footprints[kind], nets, strict=True), 1):
            if smd:
                pad = f'(pad "{k}" smd rect (at {u} {v}) (size .8 .9) (layers "F.Cu" "F.Paste" "F.Mask")'
            else:
                shape = "rect" if k == 1 else "circle"
                pad = f'(pad "{k}" thru_hole {shape} (at {u} {v}) (size 1.8 1.8) (drill 1) (layers "*.Cu" "*.Mask")'
            lib.append(pad + ")")
            fp.append(pad + f' (net {codes[n]} "/{n}"))')
        for a, b in {
            "DIP4": [
                ((0.9, -1.35), (6.72, -1.35)),
                ((0.9, 3.89), (6.72, 3.89)),
                ((1.5, -1.35), (1.5, -0.35)),
            ],
            "Axial": [((1.9, -1), (8.26, -1)), ((1.9, 1), (8.26, 1))],
        }.get(kind, []):
            line = f'(fp_line (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (layer "F.SilkS") (width .15))'
            lib.append(line)
            fp.append(line)
        (target / (kind + ".kicad_mod")).write_text("\n".join(lib + [")"]) + "\n")
        out.extend(fp + [")"])
    for i, (x, y) in enumerate([(83, 43), (154, 43), (83, 89), (154, 89)]):
        mount = (
            '(pad "" np_thru_hole circle (at 0 0) (size 3.4 3.4) (drill 3.4) (layers "*.Cu" "*.Mask"))'
        )
        out.append(
            f'(footprint "OWI:M3" (layer "F.Cu") (at {x} {y}) (attr through_hole board_only exclude_from_pos_files exclude_from_bom) (fp_text reference "H{i + 1}" (at 0 0) (layer "F.SilkS") hide {font(0.8)}) {mount})'
        )
    (target / "M3.kicad_mod").write_text(
        f'(footprint "M3" (version 20211014) (generator pcbnew) (layer "F.Cu") (attr through_hole) {mount})\n'
    )

    def wire(net, *pts, back=False):
        layer = "B.Cu" if back else "F.Cu"
        width = 0.45 if net in ("GND", "V33") else 0.3
        for (x, y), (u, v) in pairwise(pts):
            out.append(
                f'(segment (start {x} {y}) (end {u} {v}) (width {width}) (layer "{layer}") (net {codes[net]}))'
            )

    def via(net, x, y):
        out.append(f'(via (at {x} {y}) (size .8) (drill .4) (layers "F.Cu" "B.Cu") (net {codes[net]}))')

    wire("V33", (84, 60), (90, 60), (90, 54), (94, 50), (110, 50))
    wire("V33", (110, 50), (114, 54), (114, 70), (110, 74), back=True)
    wire("GND", (84, 67.62), (90, 67.62), (94, 67.62), (96, 69.62), (101, 69.62), back=True)
    via("GND", 101, 69.62)
    wire("GND", (101, 69.62), (121, 69.62))
    wire("GND", (109.16, 63), (121, 63), (121, 69.62))
    via("GND", 116, 69.62)
    via("GND", 116, 87)
    wire("GND", (116, 69.62), (116, 87), back=True)
    wire("GND", (109.16, 87), (118.95, 87))
    wire("REQ_A", (90, 62.54), (93.46, 62.54), (99, 57))
    wire("REQ_B", (90, 65.08), (95, 65.08), (95, 77), (99, 81))
    wire("REQ_A", (99, 57), (107.5, 57), (107.5, 82.5), (106, 84), back=True)
    wire("REQ_B", (99, 81), (102, 78), (102, 64), (106, 60), back=True)
    for i, ch in enumerate("AB"):
        y = 50 + 24 * i
        opp = "BA"[i]
        wire("REQ_" + ch, (99, y + 7), (99, y + 13))
        via("REQ_" + opp, 106, y + 10)
        wire("REQ_" + opp, (106, y + 10), (110.05, y + 10))
        wire(
            "GATE_" + ch,
            (109.16, y + 7),
            (110, y + 7),
            (111, y + 8),
            (112, y + 8),
            (113, y + 7),
            (117.05, y + 7),
        )
        wire("GND", (111.95, y + 10), (111.95, y + 13))
        wire("GND", (118.95, y + 7), (118.95, y + 13))
        wire("ANODE_" + ch, (120.16, y), (126, y))
        wire("SINK_" + ch, (118, y + 5), (123.54, y + 5), (126, y + 2.54))
        wire(ch + "1", (133.62, y), (149, y))
        wire(ch + "2", (133.62, y + 2.54), (149, y + 2.54))
        text("TEST " + ch, 141, y - 2.8)
        text("1", 152, y)
        text("2", 152, y + 2.54)
    for i, n in enumerate(["3V3", "A", "B", "0V"]):
        text(n, 87, 60 + 2.54 * i)
    text("OW-ISO    A", 104, 43, 1.5)
    text("BENCH ONLY", 141, 61, 1.25)
    text("NO WELDER", 141, 65)
    text("3V3 LOGIC", 89, 74)
    text("ISOLATED TEST PAIRS", 139, 86)
    (ROOT / "OW-ISO.kicad_pcb").write_text("\n".join(out + [")"]) + "\n")


if __name__ == "__main__":
    for prefix, suffix in [("fp", "pretty"), ("sym", "kicad_sym")]:
        (ROOT / (prefix + "-lib-table")).write_text(
            "("
            + prefix
            + '_lib_table (lib (name "OWI")(type "KiCad")(uri "${KIPRJMOD}/OWI.'
            + suffix
            + '")(options "")(descr "")))\n'
        )
    with (ROOT / "parts.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["ref", "value", "footprint", "x_mm", "y_mm"])
        writer.writerows(row[:5] for row in parts)
    sch()
    pcb()
