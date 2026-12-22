"""Review recorded simulator outputs in the local desktop."""

# SPDX-License-Identifier: Apache-2.0
import json
import tkinter as tk
from tkinter import filedialog, ttk

from tools.desk_copy import duplicate


class RunPanel:
    def __init__(self, window, parent):
        self.window = window
        self.rows = {}
        self.trace = []
        self.title = tk.StringVar()
        self.status = tk.StringVar()
        header = ttk.Frame(parent)
        header.pack(fill="x")
        ttk.Label(header, text="Run review", font=("DejaVu Sans", 15, "bold")).pack(side="left")
        window.button(header, "Refresh", window.events, "right")
        window.button(header, "Backup database", self.backup, "right")
        window.button(header, "Withdraw run’s job approval", self.withdraw, "right")
        self.table = window.tree(
            parent, ("Run", "Workpiece", "Revision", "Operator", "Scenario", "Status"), 6
        )
        self.table.bind("<<TreeviewSelect>>", lambda _: window.action(self.choose))
        ttk.Label(parent, textvariable=self.title, wraplength=950, font=("DejaVu Sans Mono", 10)).pack(
            anchor="w", pady=6
        )
        self.canvas = tk.Canvas(parent, background="#123548", height=202, highlightthickness=0)
        self.canvas.pack(fill="x")
        self.slider = ttk.Scale(parent, from_=0, to=0, command=lambda _: self.draw())
        self.slider.pack(fill="x", pady=8)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        self.canvas.bind(
            "<Button-1>",
            lambda e: self.slider.set(
                max(0, min(1, (e.x - 60) / max(1, self.canvas.winfo_width() - 90)))
                * max(0, len(self.trace) - 1)
            ),
        )
        ttk.Label(parent, textvariable=self.status, font=("DejaVu Sans Mono", 11)).pack(anchor="w")
        ttk.Label(
            parent,
            text="Saved trajectory samples only. Teal shows Y. Amber shows Z. The horizontal axis indexes recorded samples.",
        ).pack(anchor="w", pady=9)

    def update(self, rows):
        self.rows = {str(r["id"]): r for r in rows}
        self.table.delete(*self.table.get_children())
        for key, row in self.rows.items():
            self.table.insert(
                "",
                "end",
                iid=key,
                values=[row[k] for k in ("id", "part", "recipe", "operator", "scenario", "status")],
            )
        if rows:
            self.table.selection_set(str(rows[0]["id"]))
        self.choose()

    def choose(self):
        if not self.table.selection():
            self.trace = []
            self.title.set("No run selected")
        else:
            row = self.rows[self.table.selection()[0]]
            r = json.loads(row["detail"])
            self.trace = r.get("trace", [])
            self.title.set(
                f"{row['created']} UTC   /   {row['status']}   /   {r.get('reason') or r.get('rejection') or r.get('planner', 'Simulation')}\nRevision digest   {r.get('revision_digest', 'Earlier record')}"
            )
        self.slider.configure(to=max(0, len(self.trace) - 1))
        self.slider.set(max(0, len(self.trace) - 1))
        self.draw()

    def draw(self):
        c = self.canvas
        c.delete("all")
        if not self.trace:
            c.create_text(
                24,
                92,
                text="Select a moving burst or LinuxCNC burst run to inspect its axis samples.",
                anchor="w",
                fill="white",
            )
            self.status.set("")
            return
        w = max(100, c.winfo_width())
        step = (w - 90) / max(1, len(self.trace) - 1)
        k = min(len(self.trace) - 1, round(self.slider.get()))
        for index, color, top in [(2, "#7ce4d0", 24), (4, "#ffc46a", 122)]:
            v = [(r[2] + r[3]) / 2 if index == 2 else r[4] for r in self.trace]
            low, high = min(v), max(v)
            for y, val in [(top, high), (top + 55, low)]:
                c.create_line(60, y, w - 30, y, fill="#32546b")
                c.create_text(54, y, text=f"{val:.2f}", anchor="e", fill=color)
            if len(v) > 1:
                c.create_line(
                    *[
                        (60 + i * step, top + 55 * (high - a) / max(0.001, high - low))
                        for i, a in enumerate(v)
                    ],
                    fill=color,
                    width=2,
                )
        c.create_line(60 + k * step, 8, 60 + k * step, 194, fill="white", dash=(4, 4))
        t, x, l, r, z, n, phase, fault, *_ = self.trace[k]
        self.status.set(
            f"{t / 1000:6.3f} s    X {x:.3f}    Y1 {l:.3f}    Y2 {r:.3f}    Z {z:.3f}    Bursts {n}    PLC {phase}    Fault {fault}"
        )

    def backup(self):
        self.window.desk.require("operator")
        db = self.window.desk.db.execute("PRAGMA database_list").fetchone()[2]
        if not db:
            raise ValueError("Persistent database required. Use JSON export in the temporary demo.")
        path = filedialog.asksaveasfilename(defaultextension=".sqlite")
        if path:
            summary = duplicate(db, path)
            self.window.status.set(f"Verified backup with {summary['counts']['runs']} runs")

    def withdraw(self):
        if not self.table.selection():
            raise ValueError("Select a saved run first")
        key = self.rows[self.table.selection()[0]]["recipe"]
        self.window.desk.withdraw(key)
        self.window.refresh(key)
        self.window.status.set(f"Review withdrawn for revision {key}")
