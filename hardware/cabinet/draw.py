"""Draw the cabinet circuit: one A3 page per sheet, plus cables, plate and door."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle

from ..board.schematic import CONNECTORS
from . import plate
from .circuit import DEVICES, EXTRA_CABLES, SHEETS, Net, Pin, Two, Wiring

W, H = 420.0, 297.0
INK, FIELD, SOFT = "#1a1a1a", "#1f5f99", "#777777"
SIGNAL = {f"{c}.{i}": n for c, (_, nets) in CONNECTORS.items() for i, n in enumerate(nets, 1)}
MAX = 14  # columns per page


class Page:
    def __init__(self, title: str, number: str, note: str = ""):
        self.fig = plt.figure(figsize=(W / 25.4, H / 25.4))
        self.ax = ax = self.fig.add_axes((0, 0, 1, 1))
        ax.set_xlim(0, W)
        ax.set_ylim(0, H)
        ax.axis("off")
        ax.add_patch(Rectangle((8, 8), W - 16, H - 16, fill=False, lw=0.8, ec=INK))
        ax.plot([8, W - 8], [22, 22], color=INK, lw=0.8)
        self.text(12, 13.5, f"OpenWeld gantry cabinet    {title}", 11, weight="bold")
        self.text(W - 12, 13.5, f"Sheet {number}    CERN-OHL-S-2.0    Not built, not tested. Have it checked by a qualified electrician.", 8, ha="right")
        if note:
            self.text(12, H - 16, note, 9, color=SOFT)

    def text(self, x, y, s, size=7.0, **kw):
        kw.setdefault("color", INK)
        kw.setdefault("va", "center")
        self.ax.text(x, y, s, fontsize=size, **kw)

    def line(self, *pts, lw=0.9, color=INK, **kw):
        self.ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, lw=lw, solid_capstyle="round", **kw)


def _symbol(page: Page, e: Two, x: float, y: float) -> float:
    """Draw a two-pin element centred at (x, y). Returns half its height."""
    colour = FIELD if DEVICES[e.dev].cable else INK
    h = 6.5
    ax = page.ax
    if e.kind in ("no", "nc", "main", "ssr"):
        page.line((x, y + h), (x, y + 2.6), color=colour)
        page.line((x, y - h), (x, y - 2.6), color=colour)
        if e.kind == "nc":
            page.line((x, y + 2.6), (x + 2.6, y + 2.6), color=colour)
            page.line((x, y - 2.6), (x + 1.9, y + 3.4), color=colour)
        else:
            page.line((x, y - 2.6), (x - 2.4, y + 2.4), color=colour)
        if e.kind == "main":
            ax.add_patch(plt.Circle((x, y + 2.6), 0.6, color=colour, fill=False, lw=0.8))
        if e.kind == "ssr":
            ax.add_patch(Rectangle((x - 4, y - 4), 8, 8, fill=False, lw=0.7, ec=colour))
    elif e.kind == "fuse":
        ax.add_patch(Rectangle((x - 1.6, y - 4), 3.2, 8, fill=False, lw=0.9, ec=colour))
        page.line((x, y + h), (x, y - h), color=colour)
    else:
        ax.add_patch(Rectangle((x - 4, y - 2.8), 8, 5.6, fill=False, lw=1.0, ec=colour))
        page.line((x, y + h), (x, y + 2.8), color=colour)
        page.line((x, y - h), (x, y - 2.8), color=colour)
        if e.kind == "load":
            page.line((x - 4, y - 2.8), (x + 4, y + 2.8), color=colour, lw=0.6)
    page.text(x + 5.2, y + 1.6, e.dev, 8.5, weight="bold", color=colour)
    page.text(x + 5.2, y - 2.0, DEVICES[e.dev].name, 5.6, color=colour)
    for pin, dy in ((e.a, h - 1.2), (e.b, -h + 1.2)):
        page.text(x - 1.0, y + dy, pin.replace("TB5.", "TB5."), 5.4, ha="right", color=SOFT)
    return h


def _cross(sheet_columns, dev: str) -> str:
    """Where the contacts of a relay are used."""
    out = []
    for (s, c), column in sheet_columns.items():
        for e in column:
            if isinstance(e, Two) and e.dev == dev and e.kind != "coil":
                out.append(f"{e.a}-{e.b} /{s}.{c}")
    return "\n".join(out)


def ladder(pdf, w: Wiring) -> None:
    places = {(s, c): column for s, sheet in enumerate(SHEETS, 1) for c, column in enumerate(sheet.columns, 1)}
    refs: dict[str, list[str]] = {}
    for (s, c), column in places.items():
        for e in column:
            if isinstance(e, Net):
                refs.setdefault(e.name, []).append(f"{s}.{c}")
    for s, sheet in enumerate(SHEETS, 1):
        if sheet.table:
            table(pdf, w, s, sheet)
            continue
        size = -(-len(sheet.columns) // -(-len(sheet.columns) // MAX))  # split evenly
        pages = [sheet.columns[i : i + size] for i in range(0, len(sheet.columns), size)]
        for k, columns in enumerate(pages):
            page = Page(sheet.title, f"{s}{'abc'[k] if len(pages) > 1 else ''}", sheet.note)
            step = (W - 24) / max(len(columns), 6)
            for j, column in enumerate(columns):
                index = k * size + j + 1
                x = 12 + step * (j + 0.42)
                page.text(x, H - 24, str(index), 7, ha="center", color=SOFT)
                n = len(column)
                top, low = H - 36, 38
                gap = min(46.0, (top - low) / max(n - 1, 1))
                ys = [top - gap * i for i in range(n)]
                half = []
                for i, (e, y) in enumerate(zip(column, ys, strict=True)):
                    if isinstance(e, Net):
                        others = [r for r in refs[e.name] if r != f"{s}.{index}"]
                        up = i == 0
                        if 0 < i < n - 1:  # a branch point in the middle of a column
                            page.ax.add_patch(plt.Circle((x, y), 0.9, color=INK))
                            page.text(x + 3, y, f"{e.name}   {' '.join(others[:4])}", 7.0, weight="bold")
                            half.append(0.0)
                            continue
                        page.line((x - 5, y), (x + 5, y), lw=1.6)
                        page.text(x, y + (3.4 if up else -3.4), e.name, 8.5, ha="center", weight="bold")
                        if others:
                            shown = " ".join(others[:4]) + (" ..." if len(others) > 4 else "")
                            page.text(x, y + (7.2 if up else -7.0), shown, 5.2, ha="center", color=SOFT)
                        half.append(0.0)
                    elif isinstance(e, Pin):
                        colour = FIELD if e.dev in DEVICES and DEVICES[e.dev].cable else INK
                        page.ax.add_patch(Rectangle((x - 9, y - 4), 18, 8, fill=False, lw=1.0, ec=colour))
                        page.text(x, y + 1.6, e.dev, 7.5, ha="center", weight="bold", color=colour)
                        extra = SIGNAL.get(e.pin, "") if e.dev == "A2" else ""
                        page.text(x, y - 1.9, f"{e.pin} {extra}".strip(), 5.4, ha="center", color=colour)
                        if e.dev in DEVICES:
                            page.text(x + 10, y, DEVICES[e.dev].name, 5.2, color=SOFT)
                        half.append(4.0)
                    else:
                        half.append(_symbol(page, e, x, y))
                        if e.kind == "coil":
                            page.text(x + 5.2, y - 4.6, _cross(places, e.dev), 5.0, va="top", color=SOFT)
                for i in range(n - 1):
                    a, b = column[i], column[i + 1]
                    y0, y1 = ys[i] - half[i], ys[i + 1] + half[i + 1]
                    page.line((x, y0), (x, y1))
                    pa = a.bottom if isinstance(a, Two) else a if isinstance(a, Pin) else None
                    pb = b.top if isinstance(b, Two) else b if isinstance(b, Pin) else None
                    net = a.name if isinstance(a, Net) else b.name if isinstance(b, Net) else w.net_of(pa)
                    ends = [(p, t) for p in (pa, pb) if p and (t := w.terminals.get((net, p.id)))]
                    span = y0 - y1
                    for p, (strip, number, cable, core) in ends:
                        near = y0 - span * 0.2 if p is pa else y1 + span * 0.2
                        if len(ends) == 1:
                            near = (y0 + y1) / 2
                        page.ax.add_patch(plt.Circle((x, near), 1.1, fc="white", ec=INK, lw=0.9, zorder=3))
                        page.text(x + 2.4, near, f"{strip}:{number}", 5.8)
                        page.text(x - 2.4, near, f"{cable}.{core}", 5.2, ha="right", color=FIELD)
                    page.text(x + (-2.0 if ends else 1.6), (y0 + y1) / 2 + (3.2 if ends else 0), str(w.number[net]), 5.4, ha="right" if ends else "left", color="#a03000")
            pdf.savefig(page.fig)
            plt.close(page.fig)


def _table(page: Page, x: float, y: float, widths, rows, size=6.4, step=4.6, head=True) -> float:
    for r, row in enumerate(rows):
        cx = x
        for cell, wide in zip(row, widths, strict=True):
            page.text(cx + 1, y, str(cell), size, weight="bold" if head and r == 0 else "normal")
            cx += wide
        page.line((x, y - step / 2), (x + sum(widths), y - step / 2), lw=0.6 if r == 0 and head else 0.15, color=INK if r == 0 else SOFT)
        y -= step
    return y


def table(pdf, w: Wiring, s: int, sheet) -> None:
    rows = []
    for column in sheet.columns:
        a, b = column[0], column[-1]
        net = w.net_of(a)
        t = w.terminals.get((net, b.id))
        rows.append((f"{a.dev}", a.pin, w.number[net], f"{t[0]}:{t[1]}" if t else "direct", f"{t[2]}.{t[3]}" if t else "-", b.dev, b.pin, DEVICES[b.dev].name))
    page = Page(sheet.title, str(s), sheet.note)
    head = ("From", "Terminal", "Wire", "Strip", "Cable.core", "To", "Pin", "Device")
    half = 24
    for k in range(0, len(rows), half):
        _table(page, 14 + 202 * (k // half), H - 32, (18, 24, 18, 24, 24, 18, 18, 44), [head, *rows[k : k + half]], step=9.0, size=7.5)
    pdf.savefig(page.fig)
    plt.close(page.fig)


def cables(pdf, rows: list[dict]) -> None:
    page = Page("Cables", "14", "Lengths come from the cable routes in hardware/mechanical. Cores are numbered as in the circuit.")
    body = [(r["id"], r["from"], r["to"], r["type"], r["cores"], r["length_m"]) for r in rows]
    _table(page, 14, H - 30, (18, 82, 104, 124, 22, 22), [("Cable", "From", "To", "Type", "Cores used", "Length m"), *body], size=7.0, step=6.6)
    pdf.savefig(page.fig)
    plt.close(page.fig)


def layout(pdf) -> None:
    page = Page("Plate and door", "15", "Plate 545 x 745 mm for a wall box 600 x 800 x 250. Welding circuit parts sit on the right, away from the electronics.")
    k = 0.32
    ox, oy = 24, H - 28
    pw, ph = plate.PLATE
    page.ax.add_patch(Rectangle((ox, oy - ph * k), pw * k, ph * k, fill=False, lw=1.2, ec=INK))
    for x, y, a, b in plate.DUCTS:
        page.ax.add_patch(Rectangle((ox + x * k, oy - (y + b) * k), a * k, b * k, fc="#eeeeee", ec=SOFT, lw=0.4))
    for name, (x, y, a, b) in plate.boxes().items():
        weld = name in plate.WELDING_SIDE
        page.ax.add_patch(Rectangle((ox + x * k, oy - (y + b) * k), a * k, b * k, fc="#fbe9dd" if weld else "white", ec=INK, lw=0.9))
        page.text(ox + (x + a / 2) * k, oy - (y + b / 2) * k, name, 6.0, ha="center", rotation=90 if a < 40 and b > a else 0, weight="bold")
    dx = 222
    page.ax.add_patch(Rectangle((dx, oy - 800 * k * 0.93), 600 * k * 0.93, 800 * k * 0.93, fill=False, lw=1.2, ec=INK))
    page.text(dx + 89, oy - 6, "Door, seen from outside", 8, ha="center")
    for name, x, y, r, c in (("Q0", 100, 150, 32, "#c62828"), ("S1", 480, 150, 24, "#c62828"), ("S5", 180, 330, 13, "#1f5f99"), ("S4", 300, 330, 14, "#444444"), ("S6", 420, 330, 13, "#999999")):
        px, py = dx + x * k * 0.93, oy - y * k * 0.93
        page.ax.add_patch(plt.Circle((px, py), r * k * 0.93, fc="white", ec=c, lw=2.0))
        page.text(px, py, name, 6.5, ha="center", weight="bold")
        page.text(px, py - r * k - 4, DEVICES[name].name, 6.0, ha="center")
    n = plate.numbers()
    y = oy - 180
    for line in (
        f"Heat in the box about {n['heat_w']:.0f} W, about {n['rise_k']:.0f} K above the room without a fan (IEC 60890 estimate).",
        f"24 V: about {n['load_24v_a']} A of {n['supply_24v_a']:.0f} A.   36 V: about {n['load_36v_a']} A of {n['supply_36v_a']} A.   Mains: about {n['mains_a']} A, without the welder.",
        "E-stop S1 and reset S5 must be reachable with the whole cell in view.",
    ):
        page.text(dx + 4, y, line, 6.6)
        y -= 6
    pdf.savefig(page.fig)
    plt.close(page.fig)


def contents(pdf) -> None:
    page = Page("Contents and reading guide", "0")
    rows = [("Sheet", "Title"), *[(str(i), s.title) for i, s in enumerate(SHEETS, 1)], ("14", "Cables"), ("15", "Plate and door")]
    _table(page, 14, H - 34, (18, 120), rows, size=9, step=8)
    guide = [
        ("Blue", "Part outside the cabinet plate: door, machine or welder"),
        ("XF:12", "Terminal 12 on strip XF"),
        ("W42.3", "Core 3 of cable W42"),
        ("503", "Wire number. Every wire on the same potential has the same number"),
        ("/6.2", "Contact or net also on sheet 6, column 2"),
        ("XV", "Distribution blocks: 24V, 0V and other shared potentials"),
        ("XM, XP", "Mains supply; motors and fan"),
        ("XD, XF", "Cabinet door; machine signals"),
        ("XW", "Welding circuit. Not isolated from the torch: never touch while the welder is on"),
    ]
    _table(page, 210, H - 34, (30, 160), [("Sign", "Meaning"), *guide], size=8.5, step=8)
    pdf.savefig(page.fig)
    plt.close(page.fig)


def draw(path: Path, w: Wiring, cable_rows: list[dict]) -> None:
    with PdfPages(path, metadata={"CreationDate": None}) as pdf:
        contents(pdf)
        ladder(pdf, w)
        cables(pdf, cable_rows)
        layout(pdf)


__all__ = ["draw", "EXTRA_CABLES"]
