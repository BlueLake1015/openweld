"""Build and check the OW-WS1 layout. Runs under the Python that ships with KiCad (module pcbnew).

    /usr/bin/python3 layout.py place  FOLDER      parts, areas and rules
    /usr/bin/python3 layout.py export FOLDER      the file for the router
    /usr/bin/python3 layout.py finish FOLDER      read the routes, fill the copper areas, save
"""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import re
import sys
from pathlib import Path

import pcbnew

NAME, OX, OY = "OW-WS1", 60.0, 40.0
LIBRARY = "/usr/share/kicad/footprints"
mm = pcbnew.FromMM


def at(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def parse(text):
    stack = [[]]
    for tok in re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()]+', text):
        if tok == "(":
            stack.append([])
        elif tok == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(tok.strip('"'))
    return stack[0][0]


def find(x, key):
    return [e for e in x if isinstance(e, list) and e[0] == key]


def value(x, key):
    found = find(x, key)
    return found[0][1] if found and len(found[0]) > 1 else ""


def pico():
    """Raspberry Pi Pico on two 1x20 sockets, USB end at the top."""
    f = pcbnew.FOOTPRINT(None)
    f.SetFPID(pcbnew.LIB_ID("OW", "Pico"))
    f.SetAttributes(pcbnew.FP_THROUGH_HOLE)
    for n in range(1, 41):
        p = pcbnew.PAD(f)
        p.SetNumber(str(n))
        p.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
        p.SetShape(pcbnew.PAD_SHAPE_RECT if n == 1 else pcbnew.PAD_SHAPE_CIRCLE)
        p.SetSize(pcbnew.VECTOR2I(mm(1.7), mm(1.7)))
        p.SetDrillSize(pcbnew.VECTOR2I(mm(1.02), mm(1.02)))
        p.SetLayerSet(pcbnew.PAD.PTHMask())
        x = -8.89 if n <= 20 else 8.89
        y = -24.13 + 2.54 * (n - 1) if n <= 20 else 24.13 - 2.54 * (n - 21)
        p.SetPos0(pcbnew.VECTOR2I(mm(x), mm(y)))
        p.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        f.Add(p)
    for layer, w, grow in ((pcbnew.F_SilkS, 0.15, 0.0), (pcbnew.F_CrtYd, 0.05, 0.25)):
        r = pcbnew.FP_SHAPE(f, pcbnew.SHAPE_T_RECT)
        r.SetStart0(pcbnew.VECTOR2I(mm(-10.5 - grow), mm(-25.5 - grow)))
        r.SetEnd0(pcbnew.VECTOR2I(mm(10.5 + grow), mm(25.5 + grow)))
        r.SetLayer(layer)
        r.SetWidth(mm(w))
        f.Add(r)
    return f


def rect_zone(board, net, layer, x0, y0, x1, y1, name="", keepout=False, priority=0, corners=None):
    z = pcbnew.ZONE(board)
    if keepout:
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowCopperPour(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        z.SetLayerSet(pcbnew.LSET.AllCuMask())
    else:
        z.SetNet(net)
        z.SetLayer(layer)
        z.SetAssignedPriority(priority)
        z.SetLocalClearance(mm(0.3))
        z.SetMinThickness(mm(0.25))
        z.SetThermalReliefGap(mm(0.3))
        z.SetThermalReliefSpokeWidth(mm(0.5))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.SetZoneName(name)
    line = z.Outline()
    line.NewOutline()
    for x, y in corners or ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        line.Append(at(x, y))
    board.Add(z)
    return z


def pour(board, nets, spec, layers):
    w, h = spec["size"]
    m0, m1 = spec["moat"]
    right = max(a[2] for a in spec["floating"].values()) + (m1 - m0)
    for layer in layers:
        rect_zone(board, nets["GND"], layer, 0.6, 0.6, w - 0.6, m0, "GND")
        rect_zone(board, nets["GND"], layer, right, m0 - 0.5, w - 0.6, h - 0.6, "GND", priority=1)
        for net, (x0, y0, x1, y1) in spec["floating"].items():
            rect_zone(board, nets[net], layer, x0, y0, x1, y1, net)


def text(board, s, x, y, size=1.0, angle=0, layer=pcbnew.F_SilkS, align=pcbnew.GR_TEXT_H_ALIGN_CENTER):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetPosition(at(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(max(0.15, size * 0.15)))
    t.SetTextAngleDegrees(angle)
    t.SetHorizJustify(align)
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    board.Add(t)


def place(folder):
    spec = json.loads((folder / "place.json").read_text())
    tree = parse((folder / "netlist.net").read_text())
    path = folder / f"{NAME}.kicad_pcb"
    board = pcbnew.NewBoard(str(path))
    board.SetCopperLayerCount(4)
    board.SetLayerName(pcbnew.In1_Cu, "GND1.Cu")
    board.SetLayerName(pcbnew.In2_Cu, "GND2.Cu")
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    board.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)
    nets, pads = {}, {}
    for n in find(find(tree, "nets")[0], "net"):
        name = value(n, "name")
        net = pcbnew.NETINFO_ITEM(board, name)
        board.Add(net)
        nets[name.lstrip("/")] = net
        for node in find(n, "node"):
            pads[value(node, "ref"), value(node, "pin")] = net
    for c in find(find(tree, "components")[0], "comp"):
        ref, fp = value(c, "ref"), value(c, "footprint")
        lib, item = fp.split(":")
        f = pico() if lib == "OW" else pcbnew.FootprintLoad(f"{LIBRARY}/{lib}.pretty", item)
        assert f, fp
        f.SetFPID(pcbnew.LIB_ID(lib, item))
        f.SetReference(ref)
        f.SetValue(value(c, "value"))
        stamps = value(c, "tstamps")
        f.SetPath(pcbnew.KIID_PATH("/" + stamps.split()[0]))
        for p in find(c, "property"):
            if value(p, "name") == "MPN":
                f.SetProperty("MPN", value(p, "value"))
        board.Add(f)
        x, y, angle = spec["places"][ref]
        f.SetPosition(at(x, y))
        f.SetOrientationDegrees(angle)
        for p in f.Pads():
            if (ref, p.GetNumber()) in pads:
                p.SetNet(pads[ref, p.GetNumber()])
        if ref.startswith("H"):
            f.SetAttributes(pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        f.Value().SetVisible(False)
        r = f.Reference()
        r.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
        r.SetTextThickness(mm(0.12))
    w, h = spec["size"]
    edge = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
    edge.SetStart(at(0, 0))
    edge.SetEnd(at(w, h))
    edge.SetLayer(pcbnew.Edge_Cuts)
    edge.SetWidth(mm(0.1))
    board.Add(edge)
    m0, m1 = spec["moat"]
    # Copper: ground everywhere on the 24 V side, each floating circuit gets its own area.
    # The router sees only the two inner planes, so it gives every ground pad its own via.
    right = max(a[2] for a in spec["floating"].values()) + (m1 - m0)
    pour(board, nets, spec, (pcbnew.In1_Cu, pcbnew.In2_Cu))
    rect_zone(board, nets["+3V3"], pcbnew.In2_Cu, 0, 0, 0, 0, "+3V3", priority=5, corners=spec["plane_3v3"])
    fan_out(board, nets["+3V3"])
    rect_zone(board, None, None, 0.2, m0, right, m1, "isolation gap", keepout=True)
    edges = [0.2, *(v for a in sorted(spec["floating"].values()) for v in (a[0], a[2])), right]
    for a, b in zip(edges[::2], edges[1::2]):
        rect_zone(board, None, None, a, m1, b, h - 0.2, "isolation gap", keepout=True)
    for x, y in spec["holes"]:
        rect_zone(board, None, None, x - 4.2, y - 4.2, x + 4.2, y + 4.2, "screw head", keepout=True)
    for ref, (title, names) in spec["connectors"].items():
        f = board.FindFootprintByReference(ref)
        top = spec["places"][ref][1] < h / 2
        for p, name in zip(sorted((p for p in f.Pads() if p.GetNumber()), key=lambda p: int(p.GetNumber())), names):
            x = pcbnew.ToMM(p.GetPosition().x) - OX
            text(board, name.replace("24V_OUT", "24V").replace("+24V_IN", "+24V"), x, 12.0 if top else h - 12.0, 0.8, 90, align=pcbnew.GR_TEXT_H_ALIGN_RIGHT if top else pcbnew.GR_TEXT_H_ALIGN_LEFT)
        f.Reference().SetVisible(False)
        xs = [pcbnew.ToMM(p.GetPosition().x) - OX for p in f.Pads()]
        text(board, f"{ref} {title}", sum(xs) / len(xs), 0 + 1.2 if top else h - 1.2, 0.9)
    text(board, "OW-WS1 rev A  weld supervisor  CERN-OHL-S-2.0", 60, 58, 1.4)
    text(board, "NOT A SAFETY DEVICE", 60, 61.5, 1.2)
    text(board, "FLOATS WITH THE WELDING CIRCUIT", 26, 79.0, 0.9)
    text(board, "FLOATS WITH THE WELDER INPUTS", 72, 79.0, 0.9)
    pcbnew.SaveBoard(str(path), board)
    write_project(folder, spec, extra=0.03)  # the router rounds, so ask it for a little more


def export(folder):
    """In a process of its own: KiCad reads the net classes only when it first opens the project."""
    board = pcbnew.LoadBoard(str(folder / f"{NAME}.kicad_pcb"))
    assert board.FindNet("/+24V").GetNetClassName() == "Power", "net classes not loaded"
    assert pcbnew.ExportSpecctraDSN(board, str(folder / "route.dsn"))
    write_project(folder, json.loads((folder / "place.json").read_text()))


def write_project(folder, spec, extra=0.0):
    path = folder / f"{NAME}.kicad_pro"
    def net_class(name, clearance, track, via, drill):
        return {"name": name, "clearance": round(clearance + extra, 3), "track_width": track, "via_diameter": via, "via_drill": drill,
                "bus_width": 12, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25, "diff_pair_width": 0.2, "line_style": 0,
                "microvia_diameter": 0.3, "microvia_drill": 0.1, "pcb_color": "rgba(0, 0, 0, 0.000)",
                "schematic_color": "rgba(0, 0, 0, 0.000)", "wire_width": 6}
    path.write_text(json.dumps({
        "board": {"design_settings": {
            "rules": {"min_clearance": 0.2, "min_copper_edge_clearance": 0.4, "min_hole_clearance": 0.25, "min_hole_to_hole": 0.3,
                      "min_track_width": 0.2, "min_through_hole_diameter": 0.3, "min_via_annular_width": 0.13, "min_via_diameter": 0.6,
                      "min_resolved_spokes": 1, "min_silk_clearance": 0.0, "min_text_height": 0.7, "min_text_thickness": 0.08},
            "rule_severities": {"lib_footprint_issues": "ignore", "lib_footprint_mismatch": "ignore", "silk_over_copper": "ignore",
                                "silk_overlap": "ignore", "silk_edge_clearance": "ignore"},
        }},
        "erc": {"rule_severities": {"lib_symbol_issues": "ignore", "footprint_link_issues": "ignore"}},
        "meta": {"filename": path.name, "version": 1},
        "net_settings": {
            "classes": [net_class("Default", 0.2, 0.25, 0.7, 0.35), net_class("Power", 0.2, 0.8, 0.9, 0.45), net_class("Coil", 0.2, 0.6, 0.8, 0.4),
                        net_class("Touch", 0.2, 0.6, 0.8, 0.4), net_class("Setting", 0.2, 0.25, 0.7, 0.35)],
            "meta": {"version": 3},
            "netclass_patterns": [{"netclass": c, "pattern": n if n.startswith("Net-") else "/" + n} for n, c in spec["classes"].items()],
        },
        "sheets": [], "text_variables": {},
    }, indent=1) + "\n")  # fmt: skip
    gap = spec["moat"][1] - spec["moat"][0] - 0.15
    rows = ["(version 1)"]
    for c in ("Touch", "Setting"):
        rows.append(f'(rule "{c} isolation" (constraint clearance (min {gap:.2f}mm)) (condition "A.NetClass == \'{c}\' && B.NetClass != \'{c}\' && B.NetName != \'\'"))')
    # The full welding voltage can stand between these two if relay K2 ever fails.
    rows.append('(rule "Touch leads" (constraint clearance (min 0.6mm)) (condition "A.NetName == \'/S+\' && B.NetName == \'/S-\'"))')
    (folder / f"{NAME}.kicad_dru").write_text("\n".join(rows) + "\n")


def stitch(board, pitch=9.0):
    """Tie the outer ground areas to the inner planes: one via per copper island, plus a coarse grid."""
    r, gap, hole = 0.3, 0.205, 0.15
    tracks = [t for t in board.GetTracks()]
    pads = [p for f in board.GetFootprints() for p in f.Pads()]
    holes = [(p.GetPosition(), pcbnew.ToMM(max(p.GetDrillSize())) / 2) for p in pads if p.GetDrillSize()[0]]
    holes += [(t.GetPosition(), pcbnew.ToMM(t.GetDrillValue()) / 2) for t in tracks if t.Type() == pcbnew.PCB_VIA_T]
    keep = [z for z in board.Zones() if z.GetIsRuleArea()]

    shapes = {}  # net -> outlines of the pads, grown by the via size
    for d in pads:
        for grow, key in ((r + gap, "other"), (r + 0.1, "same")):
            poly = pcbnew.SHAPE_POLY_SET(d.GetEffectivePolygon())
            poly.Inflate(mm(grow + 0.01), 32)
            shapes.setdefault((d.GetNetCode(), key), []).append(poly)
    codes = {c for c, _ in shapes}

    def reach(t, p):
        a, b = t.GetStart(), t.GetEnd()
        dx, dy, px, py = b.x - a.x, b.y - a.y, p.x - a.x, p.y - a.y
        u = max(0.0, min(1.0, (px * dx + py * dy) / (dx * dx + dy * dy))) if dx or dy else 0.0
        return ((px - u * dx) ** 2 + (py - u * dy) ** 2) ** 0.5 - t.GetWidth() / 2

    def free(p, net):
        if any(z.Outline().Contains(p) or z.Outline().CollideEdge(p, None, mm(r + gap)) for z in keep):
            return False
        if any((p - q).EuclideanNorm() < mm(h + hole + 0.3) for q, h in holes):
            return False
        if any(t.GetNetCode() != net and reach(t, p) < mm(r + gap) for t in tracks):
            return False
        return not any(s.Contains(p) for c in codes for s in shapes[c, "same" if c == net else "other"])

    def via(p, z):
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(p)
        v.SetWidth(mm(2 * r))
        v.SetDrill(mm(2 * hole))
        v.SetNet(z.GetNet())
        board.Add(v)
        tracks.append(v)
        holes.append((p, hole))

    added = failed = 0
    for z in board.Zones():
        if z.GetIsRuleArea():
            continue
        layer = z.GetLayer()
        if layer not in (pcbnew.F_Cu, pcbnew.B_Cu):
            continue
        poly = z.GetFilledPolysList(layer)
        for i in range(poly.OutlineCount()):
            one = pcbnew.SHAPE_POLY_SET(poly.COutline(i))
            inside = [t for t in tracks if t.Type() == pcbnew.PCB_VIA_T and t.GetNetCode() == z.GetNetCode() and one.Contains(t.GetPosition())]
            tied = inside or any(p.GetDrillSize()[0] and p.GetNetCode() == z.GetNetCode() and one.Contains(p.GetPosition()) for p in pads)
            box = one.BBox()
            step = pitch if tied else 0.15
            spots = []
            y = box.GetTop() + mm(step / 2)
            while y < box.GetBottom():
                x = box.GetLeft() + mm(step / 2)
                while x < box.GetRight():
                    spots.append(pcbnew.VECTOR2I(int(x), int(y)))
                    x += mm(step)
                y += mm(step)
            for p in spots:
                if one.Contains(p) and not one.CollideEdge(p, None, mm(r + 0.02)) and free(p, z.GetNetCode()):
                    via(p, z)
                    added += 1
                    if not tied:
                        break
            else:
                if not tied:
                    failed += 1
                    c = box.GetCenter()
                    print(f"no room for a via near {pcbnew.ToMM(c.x) - OX:.1f}, {pcbnew.ToMM(c.y) - OY:.1f} on {board.GetLayerName(layer)}")
    print(f"{added} ground vias added, {failed} islands without one")


def fan_out(board, net):
    """Give every surface pad of a net its own via to the plane below. The router does not manage that by itself."""
    r, hole, wide = 0.35, 0.175, 0.3
    pads = [p for f in board.GetFootprints() for p in f.Pads()]
    grown = {}
    for grow in (r + 0.25, wide / 2 + 0.25):
        grown[grow] = []
        for d in pads:
            poly = pcbnew.SHAPE_POLY_SET(d.GetEffectivePolygon())
            poly.Inflate(mm(grow), 32)
            grown[grow].append((d.GetNetCode(), poly))
    vias = []
    for pad in pads:
        if pad.GetNetCode() != net.GetNetCode() or pad.GetDrillSize()[0]:
            continue
        a = pad.GetPosition()
        best = None
        for reach in (1.5, 1.8, 2.1, 2.5, 3.0):
            for k in range(16):
                p = pcbnew.VECTOR2I(int(a.x + mm(reach) * math.cos(k * math.pi / 8)), int(a.y + mm(reach) * math.sin(k * math.pi / 8)))
                if any(s.Contains(p) for _, s in grown[r + 0.25]) or any((p - q).EuclideanNorm() < mm(1.0) for q in vias):
                    continue
                steps = [pcbnew.VECTOR2I(int(a.x + (p.x - a.x) * u / 12), int(a.y + (p.y - a.y) * u / 12)) for u in range(13)]
                if any(n != net.GetNetCode() and s.Contains(q) for n, s in grown[wide / 2 + 0.25] for q in steps):
                    continue
                best = p
                break
            if best:
                break
        assert best, f"no place for a via at {pad.GetParent().GetReference()}"
        vias.append(best)
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(best)
        v.SetWidth(mm(2 * r))
        v.SetDrill(mm(2 * hole))
        v.SetNet(net)
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(a)
        t.SetEnd(best)
        t.SetWidth(mm(wide))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(net)
        for item in (v, t):
            item.SetLocked(True)
            board.Add(item)


def finish(folder):
    path = folder / f"{NAME}.kicad_pcb"
    placed = folder / "placed.kicad_pcb"
    if not placed.exists():
        placed.write_bytes(path.read_bytes())
    path.write_bytes(placed.read_bytes())
    board = pcbnew.LoadBoard(str(path))
    ses = (folder / "route.ses").read_text()
    # KiCad 7 can only import a session into its own window, so read the routes here.
    tree = parse(ses)
    routes = find(tree, "routes")[0]
    res = find(routes, "resolution")[0]
    scale = {"um": 1e-3, "mm": 1.0, "mil": 0.0254}[res[1]] / float(res[2])
    names = {n.GetNetname(): n for n in board.GetNetInfo().NetsByNetcode().values()}
    layer = {"F.Cu": pcbnew.F_Cu, "GND1.Cu": pcbnew.In1_Cu, "GND2.Cu": pcbnew.In2_Cu, "B.Cu": pcbnew.B_Cu}
    point = lambda x, y: pcbnew.VECTOR2I(mm(round(float(x) * scale, 4)), mm(round(-float(y) * scale, 4)))
    count = 0
    for net in find(find(routes, "network_out")[0], "net"):
        for wire in find(net, "wire"):
            p = find(wire, "path")[0]
            xy = [point(p[i], p[i + 1]) for i in range(3, len(p) - 1, 2)]
            for a, b in zip(xy, xy[1:]):
                if a == b:
                    continue
                t = pcbnew.PCB_TRACK(board)
                t.SetStart(a)
                t.SetEnd(b)
                t.SetWidth(mm(float(p[2]) * scale))
                t.SetLayer(layer[p[1]])
                t.SetNet(names[net[1]])
                board.Add(t)
                count += 1
        for via in find(net, "via"):
            size, drill = map(float, re.search(r"_(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)_um", via[1]).groups())
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(point(via[2], via[3]))
            v.SetWidth(mm(size / 1000))
            v.SetDrill(mm(drill / 1000))
            v.SetNet(names[net[1]])
            board.Add(v)
    pour(board, {k.lstrip("/"): v for k, v in names.items()}, json.loads((folder / "place.json").read_text()), (pcbnew.F_Cu, pcbnew.B_Cu))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    stitch(board)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.BuildConnectivity()
    pcbnew.SaveBoard(str(path), board)
    want = {"Power": 0.8, "Coil": 0.6, "Touch": 0.6, "Setting": 0.25, "Default": 0.25}
    thin = {t.GetNetname() for t in board.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and pcbnew.ToMM(t.GetWidth()) < want[t.GetNet().GetNetClassName()] - 0.01}
    if thin:
        raise SystemExit(f"ERROR: tracks too thin: {sorted(thin)}")
    print(f"{count} track pieces, {board.GetConnectivity().GetUnconnectedCount(False)} connections missing")


if __name__ == "__main__":
    {"place": place, "export": export, "finish": finish}[sys.argv[1]](Path(sys.argv[2]))
