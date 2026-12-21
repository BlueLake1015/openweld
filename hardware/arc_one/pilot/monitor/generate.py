"""Generate KiCad connector-only Pico monitor carrier. No actuators."""

# SPDX-License-Identifier: Apache-2.0
import itertools
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

OUT = Path(__file__).parent


def uid(s):
    return str(uuid5(NAMESPACE_URL, "openweld/monitor/A/" + s))


# Top view, Pico USB faces north. Two 20-pin socket strips. Numbers on J4
# run top to bottom so J4.1 is physical pin 40 of the Pico.
ports = {
    "J1": ("A_FEEDBACK", 93, 59.54, ["GND_A", "3V3", "SAFE_FB", "KEY_LIVE", "DOOR", "GAS"]),
    "J2": ("B_FEEDBACK", 93, 77.32, ["GND_B", "3V3", "FUME", "K1_FB", "K2_FB"]),
    "J3": (
        "PICO_LEFT",
        110,
        57,
        [None, None, "GND_A", "SAFE_FB", "KEY_LIVE", "DOOR", "GAS", "GND_B", "FUME", "K1_FB", "K2_FB"]
        + [None] * 9,
    ),
    "J4": ("PICO_RIGHT", 127.78, 57, [None] * 4 + ["3V3"] + [None] * 15),
}


def xy(ref, n):
    _, x, y, _ = ports[ref]
    return x, round(y + (n - 1) * 2.54, 4)


def font(s):
    return f"(effects (font (size {s} {s})))"


def net_name(ref, i, n):
    return f"/{n}" if n else f"unconnected-({ref}-Pad{i + 1})"


def pcb():
    out = [
        "(kicad_pcb (version 20211014) (generator pcbnew)",
        "(general (thickness 1.6))",
        '(paper "A4")',
        '(layers (0 "F.Cu" signal) (31 "B.Cu" signal) (36 "B.SilkS" user "b.silkscreen") (37 "F.SilkS" user "f.silkscreen") (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user))',
        '(gr_rect (start 83 51) (end 139 112) (layer "Edge.Cuts") (width 0.1) (fill none))',
    ]
    nets = {net_name(ref, i, n) for ref, (_, _, _, pins) in ports.items() for i, n in enumerate(pins)}
    codes = {n: i + 1 for i, n in enumerate(sorted(nets))}
    for n, i in codes.items():
        out.append(f'(net {i} "{n}")')

    def label(t, x, y, size=0.85):
        out.append(
            f'(gr_text "{t}" (at {x} {y}) (layer "F.SilkS") (effects (font (size {size} {size}) (thickness 0.15))))'
        )

    for ref, (value, x, y, pins) in ports.items():
        out.append(
            f'(footprint "OW:Row{len(pins)}" (layer "F.Cu") (at {x} {y}) (attr through_hole) (path "/{uid(ref)}")'
        )
        out.append(f'(fp_text reference "{ref}" (at 0 -2.35) (layer "F.SilkS") {font(0.8)})')
        out.append(f'(fp_text value "{value}" (at 0 -4.5) (layer "F.Fab") hide {font(0.8)})')
        for i, n in enumerate(pins):
            name = net_name(ref, i, n)
            net = f'(net {codes[name]} "{name}")'
            shape = "rect" if not i else "circle"
            out.append(
                f'(pad "{i + 1}" thru_hole {shape} (at 0 {2.54 * i:.3f}) (size 1.75 1.75) (drill 1) (layers "*.Cu" "*.Mask") {net})'
            )
        out.append(")")
    for i, (x, y) in enumerate([(87, 55), (135, 55), (87, 108), (135, 108)]):
        out.append(
            f'(footprint "OW:M3" (layer "F.Cu") (at {x} {y}) (attr through_hole board_only exclude_from_pos_files exclude_from_bom) (fp_text reference "H{i + 1}" (at 0 0) (layer "F.SilkS") hide {font(0.8)}) (pad "" np_thru_hole circle (at 0 0) (size 3.4 3.4) (drill 3.4) (layers "*.Cu" "*.Mask")))'
        )
    for ref in ("J1", "J2"):
        for i, n in enumerate(ports[ref][3]):
            label(n, 100, xy(ref, i + 1)[1])
    label("USB", 119, 54)
    label("40", 131, 57)
    label("1", 107, 57)
    label("OW MON A", 96, 94, 1.4)
    label("LOGIC ONLY", 96, 98)
    label("NO 24 V", 96, 101)
    label("REVIEW ONLY", 96, 104)

    def route(n, pts, layer="F.Cu", width=0.35):
        for (x, y), (u, v) in itertools.pairwise(pts):
            out.append(
                f'''(segment (start {x} {y}) (end {u} {v}) (width {width}) (layer "{layer}") (net {codes["/" + n]}))'''
            )

    for ref in ("J1", "J2"):
        for i, n in enumerate(ports[ref][3], 1):
            if n == "3V3":
                continue
            a = xy(ref, i)
            b = xy("J3", ports["J3"][3].index(n) + 1)
            route(n, [a, b] if a[1] == b[1] else [a, (98, a[1]), (98 + abs(a[1] - b[1]), b[1]), b])
    route(
        "3V3",
        [
            xy("J4", 5),
            (119, 67.16),
            (119, 53),
            (93, 53),
            (90.75, 55.25),
            (90.75, 62.08),
            xy("J1", 2),
            (95.5, 62.08),
            (95.5, 79.86),
            xy("J2", 2),
        ],
        "B.Cu",
        0.5,
    )
    (OUT / "OW-MON.kicad_pcb").write_text("\n".join(out + [")"]) + "\n")


def schematic():
    root = uid("sheet")
    out = [
        f'(kicad_sch (version 20230121) (generator eeschema) (uuid {root}) (paper "A4")',
        '(title_block (title "OpenWeld | USB Pico feedback monitor") (rev "A - REVIEW ONLY"))',
        "(lib_symbols",
    ]
    for count in (5, 6, 20):
        out.append(f'(symbol "OW:Row{count}" (pin_names (offset 1.27)) (in_bom yes) (on_board yes)')
        out.append(
            f'(property "Reference" "J" (at 0 5.08 0) {font(1.27)}) (property "Value" "Row{count}" (at 0 2.54 0) {font(1.27)})'
        )
        out.append(
            f'(symbol "Row{count}_1_1" (rectangle (start -2.54 1.27) (end 2.54 {-2.54 * count + 1.27:.2f}) (stroke (width 0.25) (type default)) (fill (type background)))'
        )
        for i in range(count):
            out.append(
                f'(pin passive line (at -7.62 {-i * 2.54:.2f} 0) (length 5.08) (name "~" {font(1)}) (number "{i + 1}" {font(1)}))'
            )
        out.append("))")
    symbols = "\n".join(out[3:]).replace('"OW:Row', '"Row')
    (OUT / "OW.kicad_sym").write_text(
        "(kicad_symbol_lib (version 20230121) (generator kicad_symbol_editor)\n" + symbols + ")\n"
    )
    out.append(")")
    for (ref, (val, _, _, pins)), (x, y) in zip(
        ports.items(), [(63.5, 60.96), (63.5, 95.25), (144.78, 60.96), (219.71, 60.96)]
    ):
        ident = uid(ref)
        out.append(
            f'(symbol (lib_id "OW:Row{len(pins)}") (at {x} {y} 0) (unit 1) (in_bom yes) (on_board yes) (uuid {ident})'
        )
        for i, (key, value) in enumerate(
            [("Reference", ref), ("Value", val), ("Footprint", f"OW:Row{len(pins)}")]
        ):
            fx = font(1.27) if i < 2 else "(effects (font (size 1 1)) hide)"
            out.append(f'(property "{key}" "{value}" (at {x} {y - 6 + i * 2.54} 0) {fx})')
        for i in range(len(pins)):
            out.append(f'(pin "{i + 1}" (uuid {uid(ref + str(i))}))')
        out.append(f'(instances (project "OW-MON" (path "/{root}" (reference "{ref}") (unit 1)))))')
        for i, n in enumerate(pins):
            a, b = x - 7.62, y + i * 2.54
            tag = uid(f"net{ref}{i}")
            if n:
                out.append(
                    f'(label "{n}" (at {a} {b:.2f} 180) (effects (font (size 1.1 1.1)) (justify right bottom)) (uuid {tag}))'
                )
            else:
                out.append(f"(no_connect (at {a} {b:.2f}) (uuid {tag}))")
    for i, t in enumerate(
        [
            "OW-MON A    /    MONITOR INPUTS ONLY",
            "No field voltage. USB powered Pico. No actuator, welder or laser outputs.",
            "J3.1 = Pico pin 1, J4.1 = Pico pin 40. USB at top. GND_A and GND_B join on Pico.",
            "J1 and J2 to J8 logic pins only. See harness.csv. Field power is prohibited.",
        ]
    ):
        out.append(
            f'(text "{t}" (at 30 {19 + i * 6} 0) (effects (font (size 1.5 1.5)) (justify left bottom)) (uuid {uid(str(i))}))'
        )
    (OUT / "OW-MON.kicad_sch").write_text(
        "\n".join(out + ['(sheet_instances (path "/" (page "1"))) )']) + "\n"
    )


def libraries():
    target = OUT / "OW.pretty"
    target.mkdir(exist_ok=True)
    for count in (5, 6, 20, 0):
        name = f"Row{count}" if count else "M3"
        result = [
            f'(footprint "{name}" (version 20211014) (generator pcbnew) (layer "F.Cu") (attr through_hole)'
        ]
        for i in range(count):
            shape = "circle" if i else "rect"
            result.append(
                f'(pad "{i + 1}" thru_hole {shape} (at 0 {2.54 * i:.3f}) (size 1.75 1.75) (drill 1) (layers "*.Cu" "*.Mask"))'
            )
        if not count:
            result.append(
                '(pad "" np_thru_hole circle (at 0 0) (size 3.4 3.4) (drill 3.4) (layers "*.Cu" "*.Mask"))'
            )
        (target / (name + ".kicad_mod")).write_text("\n".join(result + [")"]) + "\n")
    for prefix, suffix in [("fp", "pretty"), ("sym", "kicad_sym")]:
        (OUT / (prefix + "-lib-table")).write_text(
            "("
            + prefix
            + '_lib_table (lib (name "OW")(type "KiCad")(uri "${KIPRJMOD}/OW.'
            + suffix
            + '")(options "")(descr "")))\n'
        )


if __name__ == "__main__":
    libraries()
    pcb()
    schematic()
