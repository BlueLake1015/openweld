"""Generate KiCad board studies. All interfaces are for offline or isolated bench review."""

# SPDX-License-Identifier: Apache-2.0
import csv
import json
from itertools import pairwise
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).parent


def ident(s):
    return str(uuid5(NAMESPACE_URL, "openweld/cell/" + s))


def font(size=1.1):
    return f"(effects (font (size {size} {size})))"


def xy(x, y):
    return f"{round(x, 4)} {round(y, 4)}"


def point(x, y):
    return xy(2.54 * x, 2.54 * y)


class Board:
    def __init__(self, name, w, h, titles, *, directory=ROOT):
        self.name = name
        self.root = directory / name
        self.root.mkdir(exist_ok=True)
        self.w, self.h = w, h
        self.titles = titles
        self.tracks = []
        self.copper = []
        self.notes = []
        self.parts = {}
        self.codes = {}
        self.shapes = {}
        self.pads = {}
        self.zones = []
        self.legend = []
        self.shapes["SO16"] = [
            (x, y * 1.27, 1.65, 0.6, 0)
            for x, order in [(-4.875, range(8)), (4.875, reversed(range(8)))]
            for y in order
        ]
        self.shapes["RC"] = [(-0.85, 0, 1.0, 1.25, 0), (0.85, 0, 1.0, 1.25, 0)]
        self.shapes["CV"] = [(0, -0.8, 1.1, 0.85, 0), (0, 0.8, 1.1, 0.85, 0)]
        self.shapes["RV"] = self.shapes["CV"]
        self.shapes["RT"] = [(0, -1.3, 1.65, 1.3, 0), (0, 1.3, 1.65, 1.3, 0)]
        for n in (2, 3, 4, 5, 6, 7, 8, 20):
            self.shapes[f"H{n}"] = [(0, j * 2.54, 1.8, 1.8, 1) for j in range(n)]
        self.shapes["Hole"] = [(0, 0, 3.4, 3.4, 3.4)]

    def code(self, n):
        return self.codes.setdefault(n, len(self.codes) + 1)

    def add(self, r, v, k, x, y, sx, sy, nets, off=(0, -2.35)):
        assert r not in self.parts
        self.parts[r] = (v, k, x, y, sx, sy, nets, off)
        for j, (pad, n) in enumerate(zip(self.shapes[k], nets, strict=True), 1):
            self.pads[f"{r}.{j}"] = (x + pad[0], y + pad[1], n)
            if k != "Hole":
                self.code(
                    n or f"unconnected-({r}-NC-Pad{j})"
                    if k == "SO16" and not n
                    else n or f"unconnected-({r}-Pad{j})"
                )

    def connect(self, *pts, width=0.25, back=False):
        net = None
        route = []
        for pt in pts:
            if isinstance(pt, str):
                a, b, n = self.pads[pt]
                assert n and (net == n or net is None), (pts, net, n)
                net = n
                route.append((a, b))
            else:
                route.append(pt)
        assert net
        layer = "B.Cu" if back else "F.Cu"
        for a, b in pairwise(route):
            if xy(*a) != xy(*b):
                self.tracks.append(
                    f'(segment (start {xy(*a)}) (end {xy(*b)}) (width {width}) (layer "{layer}") (net {self.code(net)}))'
                )

    def via(self, ref, x, y):
        self.connect(ref, (x, y), width=0.35)
        self.tracks.append(
            f'(via (at {xy(x, y)}) (size .7) (drill .35) (layers "*.Cu") (net {self.code(self.pads[ref][2])}))'.replace(
                '"*.Cu"', '"F.Cu" "B.Cu"'
            )
        )

    def domain(self, x0, x1, gnd, power):
        for layer, n in [("In1.Cu", gnd), ("In2.Cu", power)]:
            p = " ".join(
                f"(xy {xy(x, y)})" for x, y in [(x0, 41), (x1, 41), (x1, 39 + self.h), (x0, 39 + self.h)]
            )
            self.zones.append(
                f'(zone (net {self.code(n)}) (net_name "/{n}") (layer "{layer}") (hatch edge .5) (connect_pads yes (clearance .3)) (min_thickness .25) (fill yes (thermal_gap .35) (thermal_bridge_width .4)) (polygon (pts {p})))'
            )

    def silk(self, x, y, t, h=0.9):
        self.notes.append(
            f'(gr_text "{t}" (at {xy(x, y)}) (layer "F.SilkS") (effects (font (size {h} {h}) (thickness .15))))'
        )

    def holes(self):
        for i, (dx, dy) in enumerate(
            [(4, 4), (self.w - 4, 4), (4, self.h - 4), (self.w - 4, self.h - 4)]
        ):
            self.add(f"MH{i + 1}", "M3", "Hole", 80 + dx, 40 + dy, 0, 0, [None])

    def save(self):
        root = self.root
        lib = root / "OW.pretty"
        lib.mkdir(exist_ok=True)
        for p, q in (("fp", "pretty"), ("sym", "kicad_sym")):
            (root / (p + "-lib-table")).write_text(
                "("
                + p
                + '_lib_table (lib (name "OW")(type "KiCad")(uri "${KIPRJMOD}/OW.'
                + q
                + '")(options "")(descr "")))\n'
            )
        rules = {
            "min_clearance": 0.2,
            "min_copper_edge_clearance": 0.5,
            "min_hole_clearance": 0.25,
            "min_hole_to_hole": 0.25,
            "min_track_width": 0.2,
            "min_via_annular_width": 0.15,
            "min_via_diameter": 0.6,
        }
        (root / (self.name + ".kicad_pro")).write_text(
            json.dumps(
                {
                    "meta": {"filename": self.name + ".kicad_pro", "version": 1},
                    "board": {"design_settings": {"rules": rules}},
                },
                indent=2,
            )
            + "\n"
        )
        b = [
            "(kicad_pcb (version 20211014) (generator pcbnew)",
            "(general (thickness 1.6))",
            '(paper "A4")',
            '(layers (0 "F.Cu" signal) (1 "In1.Cu" power) (2 "In2.Cu" power) (31 "B.Cu" signal) (35 "F.Paste" user "f.paste") (36 "B.SilkS" user "b.silkscreen") (37 "F.SilkS" user "f.silkscreen") (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user) (49 "F.Fab" user))',
            f'(gr_rect (start 80 40) (end {80 + self.w} {40 + self.h}) (layer "Edge.Cuts") (width .1) (fill none))',
        ]
        for net, i in self.codes.items():
            b.append(f'(net {i} "{net if net.startswith("unconnected-") else "/" + net}")')
        for r, (v, k, x, y, _, _, nets, off) in self.parts.items():
            hole = k == "Hole"
            attr = "through_hole" if self.shapes[k][0][-1] else "smd"
            fp = [
                f'(footprint "OW:{k}" (layer "F.Cu") (at {xy(x, y)}) (attr {attr} {"board_only exclude_from_pos_files exclude_from_bom" if hole else ""}) (path "/{ident(self.name + r)}")',
                f'(fp_text reference "{r}" (at {xy(*off)}) (layer "F.SilkS") (effects (font (size .8 .8)) {"hide" if hole else ""}))',
                f'(fp_text value "{v}" (at 0 0) (layer "F.Fab") hide {font(0.8)})',
            ]
            mod = [
                f'(footprint "{k}" (version 20211014) (generator pcbnew) (layer "F.Cu") (attr {attr})'
            ]
            if k == "DBV5":
                mark = '(fp_line (start -1.7 -1.85) (end -1 -1.85) (layer "F.SilkS") (width .25))'
                mod.append(mark)
                fp.append(mark)
            if k in ("SO8", "PMOS"):
                px, py = (-2.7, -1.05) if k == "SO8" else (1.0, 1.94)
                line = f'(fp_line (start {px - 0.35} {py}) (end {px + 0.35} {py}) (layer "F.SilkS") (width .25))'
                mod.append(line)
                fp.append(line)
            if k == "SO16":
                for coord in [(-4.8, -1.3), (0, -1.3), (0, 10.2)]:
                    a, c = coord
                    line = f'(fp_line (start {a - 0.6} {c}) (end {a + 0.6} {c}) (layer "F.SilkS") (width .28))'
                    mod.append(line)
                    fp.append(line)
            for i, ((u, w, sz, sy, drill), n) in enumerate(zip(self.shapes[k], nets, strict=True), 1):
                if hole:
                    pad = '(pad "" np_thru_hole circle (at 0 0) (size 3.4 3.4) (drill 3.4) (layers "*.Cu" "*.Mask")'
                elif drill:
                    pad = f'(pad "{i}" thru_hole {"rect" if i == 1 else "circle"} (at {xy(u, w)}) (size {sz} {sy}) (drill {drill}) (layers "*.Cu" "*.Mask")'
                else:
                    pad = f'(pad "{i}" smd rect (at {xy(u, w)}) (size {sz} {sy}) (layers "F.Cu" "F.Paste" "F.Mask")'
                mod.append(pad + ")")
                if not hole:
                    raw = (
                        n or f"unconnected-({r}-NC-Pad{i})"
                        if k == "SO16" and not n
                        else n or f"unconnected-({r}-Pad{i})"
                    )
                    pad += f' (net {self.codes[raw]} "{"/" + n if n else raw}")'
                fp.append(pad + ")")
            b.extend(fp + [")"])
            (lib / (k + ".kicad_mod")).write_text("\n".join(mod + [")"]) + "\n")
        (root / (self.name + ".kicad_pcb")).write_text(
            "\n".join(b + self.tracks + self.zones + self.notes + [")"]) + "\n"
        )
        self.schematic()
        with (root / "parts.csv").open("w") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["design", "ref", "value", "footprint", "x_mm", "y_mm"])
            for ref, (v, k, x, y, *_) in self.parts.items():
                if k != "Hole":
                    w.writerow([self.name, ref, v, k, x, y])

    def schematic(self):
        out = []
        libs = {}
        sheet = ident(self.name)
        for ref, (v, k, _, _, x, y, nets, _) in self.parts.items():
            if k == "Hole":
                continue
            ic = k == "SO16"
            key = k
            n = len(nets)
            pins = (
                [
                    "VCC1",
                    "GND1",
                    "R",
                    "~{RE}",
                    "DE",
                    "D",
                    "NC",
                    "GND1",
                    "GND2",
                    "NC",
                    "NC",
                    "A",
                    "B",
                    "NC",
                    "GND2",
                    "VCC2",
                ]
                if ic
                else ["~"] * n
            )
            if k == "DBV5":
                pins = ["IN+", "V-", "IN-", "OUT", "V+"]
                ic = True
            if k == "SO8":
                pins = ["R", "~{RE}", "DE", "D", "GND", "A", "B", "VCC"]
                ic = True
            if k == "PMOS":
                pins = ["G", "S", "D"]
            shape = "IC" if ic else ("RC" if k in ("RT", "CV", "RC", "RV") else "header")
            w = 5 if ic else 2
            span = (n - 1) // 2 if ic else n - 1
            coords = []
            for j in range(n):
                sign = 1 if ic and j > span else -1
                coords.append((sign * (w + 2), n - 1 - j if sign == 1 else j, sign))
            lib = [
                f'(symbol "{key}" (pin_names (offset .65)) (in_bom yes) (on_board yes)',
                f'(property "Reference" "X" (at 0 5.08 0) {font()}) (property "Value" "{key}" (at 0 2.54 0) {font()}) (symbol "{key}_1_1"',
            ]
            if shape == "RC":
                lib.extend(
                    [
                        "(polyline (pts (xy -5.08 0) (xy -1.27 0)) (stroke (width .25) (type default)) (fill (type none)))",
                        "(polyline (pts (xy -5.08 -2.54) (xy -1.27 -2.54)) (stroke (width .25) (type default)) (fill (type none)))",
                    ]
                )
                if k == "CV":
                    for c in (-1.9, -0.64):
                        lib.append(
                            f"(polyline (pts (xy -3 {c}) (xy .46 {c})) (stroke (width .35) (type default)) (fill (type none)))"
                        )
                    for a, b in [(0, -0.64), (-2.54, -1.9)]:
                        lib.append(
                            f"(polyline (pts (xy -1.27 {a}) (xy -1.27 {b})) (stroke (width .25) (type default)) (fill (type none)))"
                        )
                else:
                    lib.append(
                        "(rectangle (start -2.2 0) (end -.34 -2.54) (stroke (width .25) (type default)) (fill (type none)))"
                    )
            else:
                lib.append(
                    f"(rectangle (start {point(-w, 0.6)}) (end {point(w, -span - 0.6)}) (stroke (width .25) (type default)) (fill (type background)))"
                )
            for j, (a, b, sgn) in enumerate(coords):
                kind = "output" if (k == "SO16" and j == 2) or (k == "SO8" and j == 0) else "passive"
                if k == "DBV5" and j == 3:
                    kind = "open_collector"
                lib.append(
                    f'(pin {kind} line (at {point(a, -b)} {180 if sgn == 1 else 0}) (length 5.08) (name "{pins[j]}" {font(0.95)}) (number "{j + 1}" {font(0.85)}))'
                )
            libs[key] = "\n".join(lib + ["))"])
            out.append(
                f'(symbol (lib_id "OW:{key}") (at {point(x, y)} 0) (unit 1) (in_bom yes) (on_board yes) (uuid {ident(self.name + ref)})'
            )
            for i, (name, val) in enumerate(
                [("Reference", ref), ("Value", v), ("Footprint", "OW:" + k)]
            ):
                fx = font() if i != 2 else "(effects (font (size 1 1)) hide)"
                out.append(f'(property "{name}" "{val}" (at {point(x, y - 2.25 + i * 0.85)} 0) {fx})')
            for j in range(n):
                out.append(f'(pin "{j + 1}" (uuid {ident(ref + "." + str(j))}))')
            out.append(
                f'(instances (project "{self.name}" (path "/{sheet}" (reference "{ref}") (unit 1)))))'
            )
            for j, ((a, b, sgn), name) in enumerate(zip(coords, nets, strict=True)):
                u = ident(ref + "pin" + str(j))
                if not name:
                    out.append(f"(no_connect (at {point(x + a, y + b)}) (uuid {u}))")
                else:
                    out.append(
                        f'(label "{name}" (at {point(x + a, y + b)} {180 if sgn < 0 else 0}) (effects (font (size 1.05 1.05)) (justify {"right" if sgn < 0 else "left"} bottom)) (uuid {u}))'
                    )
        for j, (x, y, t) in enumerate(self.titles):
            h = 2.2 if j == 0 else 1.45
            out.append(
                f'(text "{t}" (at {x} {y} 0) (effects (font (size {h} {h})) (justify left bottom)) (uuid {ident(t)}))'
            )
        (self.root / "OW.kicad_sym").write_text(
            "\n".join(
                [
                    "(kicad_symbol_lib (version 20230121) (generator kicad_symbol_editor)",
                    *libs.values(),
                    ")",
                ]
            )
            + "\n"
        )
        (self.root / (self.name + ".kicad_sch")).write_text(
            "\n".join(
                [
                    f'(kicad_sch (version 20230121) (generator eeschema) (uuid {sheet}) (paper "A4") (title_block (title "{self.name} / Bench review") (rev "A"))',
                    "(lib_symbols",
                    *(s.replace('(symbol "', '(symbol "OW:', 1) for s in libs.values()),
                    ")",
                    *out,
                    '(sheet_instances (path "/" (page "1"))) )',
                ]
            )
            + "\n"
        )


def receiver():
    b = Board(
        "OW-RX4",
        70,
        100,
        [
            (20, 18, "OW-RX4 A   /   Four differential receiver channels"),
            (
                20,
                25,
                "Logic 3.3 V    |    separate field supply 5 V    |    NC pins unused    |    receiver mode fixed in copper",
            ),
            (
                20,
                169,
                "R5 through R8 are optional 120 ohm terminators. Leave unpopulated unless line loading has been reviewed.",
            ),
            (
                20,
                175,
                "Do not parallel the Mesa termination. Loss of signal can read as logic high. No protective function.",
            ),
        ],
    )
    b.holes()
    b.domain(81, 111, "LGND", "L3V3")
    b.domain(119, 149, "FGND", "F5V")
    b.add("J9", "LOGIC", "H2", 96, 45, 19, 59, ["L3V3", "LGND"])
    b.add("J10", "FIELD", "H2", 134, 45, 45, 59, ["F5V", "FGND"])
    b.silk(103, 45, "3V3 / GND")
    b.silk(127, 45, "5V / COM")
    b.silk(115, 49, "OW-RX4 A", 1.25)
    b.silk(115, 136, "DIFFERENTIAL INPUTS ONLY")
    for i in range(4):
        y = 55 + 20 * i
        sx = 0 if i % 2 == 0 else 52
        sy = 17 + 20 * (i // 2)
        u = f"U{i + 1}"
        s = f"R{i + 1}"
        j = f"J{i + 1}"
        k = f"J{i + 5}"
        t = f"R{i + 5}"
        a = f"F{i + 1}_A"
        m = f"F{i + 1}_B"
        rx = f"RX{i + 1}"
        out = f"OUT{i + 1}"
        b.add(
            u,
            "ISO1430DWR",
            "SO16",
            115,
            y,
            32 + sx,
            sy,
            [
                "L3V3",
                "LGND",
                rx,
                "LGND",
                "LGND",
                "LGND",
                None,
                "LGND",
                "FGND",
                None,
                None,
                a,
                m,
                None,
                "FGND",
                "F5V",
            ],
        )
        b.add(j, "FIELD", "H3", 143, y + 3.175, 54 + sx, sy + 2, [m, a, "FGND"])
        b.add(k, "LOGIC", "H2", 87, y + 2.54, 15 + sx, sy, [out, "LGND"])
        b.add(s, "33R", "RC", 101, y + 2.54, 15 + sx, sy + 7, [out, rx])
        b.add(t, "120R DNP", "RT", 134, y + 4.445, 54 + sx, sy + 10, [m, a], (-3, 0))
        c = f"C{1 + 2 * i}"
        d = f"C{2 + 2 * i}"
        b.add(c, "100n", "CV", 107.2, y + 0.635, 24 + sx, sy + 11, ["L3V3", "LGND"])
        b.add(d, "100n", "CV", 122.8, y + 0.635, 40 + sx, sy + 11, ["F5V", "FGND"])
        for cap, x, side, p, q in [(c, 107.2, -1, 1, 2), (d, 122.8, 1, 16, 15)]:
            for n, pin, off in [(1, p, -0.165), (2, q, 1.435)]:
                ref = f"{cap}.{n}"
                b.connect(ref, f"{u}.{pin}", width=0.4)
                b.via(ref, x + side * 1.35, y + off)
        for pin in (4, 5, 6, 8):
            b.via(f"{u}.{pin}", 108.3, y + (pin - 1) * 1.27)
        b.via(u + ".9", 121.7, y + 8.89)
        b.connect(k + ".1", s + ".1")
        b.connect(s + ".2", u + ".3")
        for pin, n, off, sign in [(13, 1, 3.81, -1), (12, 2, 5.08, 1)]:
            b.connect(
                f"{u}.{pin}", (131, y + off), (131.665, y + off + 0.665 * sign), f"{t}.{n}", f"{j}.{n}"
            )
        b.silk(94, y + 2.54, out)
        b.silk(94, y + 5.08, "LGND")
        for ix, name in enumerate((m, a, "COM")):
            b.silk(138.7, y + 3.175 + ix * 2.54, name, 0.85)
    b.save()
    (b.root / "OW-RX4.kicad_dru").write_text("""(version 1)
(rule "Field to logic separation"
 (condition "((A.NetName == '/FGND' || A.NetName == '/F5V' || A.NetName == '/F*_A' || A.NetName == '/F*_B') && (B.NetName == '/LGND' || B.NetName == '/L3V3' || B.NetName == '/RX*' || B.NetName == '/OUT*'))")
 (constraint clearance (min 6mm)))
""")
    return b


def supervisor():
    b = Board(
        "OW-SUP",
        104,
        90,
        [
            (20, 18, "OW-SUP A   /   Pico supervisor bench carrier"),
            (
                20,
                25,
                "USB powered Pico. J3 pin 1 = Pico pin 1. J4 pin 1 = Pico pin 40. V33 and GND are logic only.",
            ),
            (
                20,
                167,
                "R1 and R2 are unpopulated disconnects. Use diagnostic firmware only. No welder, contactors or safety outputs.",
            ),
            (
                20,
                174,
                "J8 to J10 require separate isolated 0 to 5 V test signals. Never connect the arc circuit to this board.",
            ),
        ],
    )
    b.holes()
    b.domain(81, 183, "GND", "V33")
    a = ["SAFE_FB", "KEY_LIVE", "DOOR", "GAS"]
    c = ["FUME", "K1_FB", "K2_FB"]
    flags = ["LAMP_GREEN", "LAMP_AMBER", "LAMP_BLUE", "LAMP_RED", "PLC_TOUCH", "PLC_ARC"]
    left = [
        None,
        None,
        "GND",
        *a,
        "GND",
        *c,
        "TOUCH_N",
        "GND",
        "K1_DRV",
        "K2_DRV",
        *flags[:2],
        "GND",
        *flags[2:4],
    ]
    right = [
        None,
        None,
        "GND",
        None,
        "V33",
        None,
        "ADC_V",
        "GND",
        "ADC_HALL_5V",
        "ADC_I",
        None,
        None,
        "GND",
        None,
        None,
        None,
        None,
        "GND",
        *flags[5:3:-1],
    ]
    b.add("J3", "PICO LEFT", "H20", 124, 60, 44, 17, left)
    b.add("J4", "PICO RIGHT", "H20", 141.78, 60, 64, 17, right)
    b.add("J1", "FEEDBACK A", "H6", 89, 62.54, 23, 17, ["GND", "V33", *a])
    b.add("J2", "FEEDBACK B", "H5", 89, 80.32, 23, 29, ["GND", "V33", *c])
    for j in range(4):
        b.connect(f"J1.{3 + j}", (99, 67.62 + j * 2.54), f"J3.{4 + j}")
    for j in range(3):
        b.connect(f"J2.{3 + j}", (96, 85.4 + j * 2.54), (101.08, 80.32 + j * 2.54), f"J3.{9 + j}")
    b.add("J6", "TOUCH TEST", "H2", 89, 96, 23, 40, ["TOUCH_N", "GND"])
    b.connect("J6.1", (97, 96), (105.06, 87.94), "J3.12")
    b.add("J5", "TEST ONLY", "H4", 89, 103, 23, 50, ["V33", "TEST_A", "TEST_B", "GND"])
    for j in range(2):
        y = 93.02 + j * 2.54
        b.add(
            "R" + str(j + 1),
            "DNP",
            "RC",
            113,
            y,
            41 + j * 16,
            45,
            [["TEST_A", "TEST_B"][j], ["K1_DRV", "K2_DRV"][j]],
            (0, -1.7 if not j else 1.7),
        )
        b.connect(f"J5.{2 + j}", (96, 105.54 + j * 2.54), (108.52, y), f"R{1 + j}.1")
        b.connect(f"R{1 + j}.2", f"J3.{14 + j}")
    b.add("J7", "LOGIC PROBE", "H7", 109, 104, 75, 47, [*flags, "GND"])
    for j, p in enumerate([16, 17, 19, 20]):
        y = 104 + j * 2.54
        b.connect(f"J7.{j + 1}", (111.5 + j * 1.1, y), (111.5 + j * 1.1, 60 + (p - 1) * 2.54), f"J3.{p}")
    for j in range(2):
        y = 104 + (4 + j) * 2.54
        b.connect(
            f"J7.{5 + j}",
            (132 + j * 3, y),
            (132 + j * 3, 108.26 - 2.54 * j),
            f"J4.{20 - j}",
            back=(j == 0),
        )
    for i, channel in enumerate(("V", "SUP", "I")):
        y = 61 + i * 18
        dest = ("ADC_V", "ADC_HALL_5V", "ADC_I")[i]
        sense = "EXT_" + channel
        sx = 98
        sy = 16 + i * 13
        b.add(f"J{8 + i}", f"{channel} TEST", "H2", 176, y, sx + 8, sy, [sense, "GND"])
        b.add(f"R{3 + 2 * i}", "10k", "RC", 164, y, sx - 5, sy, [dest, sense])
        b.add(f"R{4 + 2 * i}", "15k", "RV", 158, y + 0.8, sx + 8, sy + 6, [dest, "GND"])
        b.add(f"C{i + 1}", "100n", "CV", 153, y + 0.8, sx - 5, sy + 6, [dest, "GND"])
        b.connect(f"J{8 + i}.1", f"R{3 + 2 * i}.2")
        b.connect(
            f"R{3 + 2 * i}.1",
            f"R{4 + 2 * i}.1",
            f"C{i + 1}.1",
            (147 + i, y),
            (147 + i, (75.24, 80.32, 82.86)[i]),
            f"J4.{(7, 9, 10)[i]}",
        )
        b.via(f"R{4 + 2 * i}.2", 158, y + 3)
        b.via(f"C{i + 1}.2", 153, y + 3)
        b.silk(170, y + 3, channel)
    b.silk(133, 55, "USB")
    b.silk(120, 60, "1")
    b.silk(146, 60, "40")
    b.silk(134, 47, "OW-SUP A   /   DIAGNOSTICS", 1.4)
    b.silk(162, 110, "SIMULATOR INPUTS ONLY")
    b.silk(162, 114, "NO ARC CONNECTION")
    b.silk(97, 116, "DNP LINKS")
    b.save()
    return b


if __name__ == "__main__":
    receiver()
    supervisor()
