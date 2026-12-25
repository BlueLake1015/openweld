"""Desktop simulation workflow. Default demo uses an isolated, temporary database."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import sqlite3
import subprocess
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, ttk

from openweld.tracking.spatial import calibrate
from tools.run_panel import RunPanel
from tools.station_trial import OUT
from tools.workflow import (
    EXPECTED,
    HOME,
    MODES,
    ROLES,
    STREAM,
    Desk,
    encode,
    policy_identity,
    project_sensor,
    scenarios,
    teaching,
)


class Window:
    def __init__(self, root, desk, demo):
        self.root, self.desk, self.demo = root, desk, demo
        self.points = []
        self.pose = list(HOME)
        self.data = None
        root.title("OpenWeld • Simulation workspace")
        style = ttk.Style(root)
        style.theme_use("clam")
        bg, navy, sea = "#f1f5f7", "#15364a", "#096f6c"
        root.configure(background=bg)
        style.configure(".", background=bg, foreground=navy, font=("DejaVu Sans", 10))
        style.configure("TNotebook", borderwidth=0)
        style.configure("TNotebook.Tab", padding=(16, 8), background="#dce8ee")
        style.map("TNotebook.Tab", background=[("selected", navy)], foreground=[("selected", "white")])
        style.configure("TButton", background="#dae8eb", padding=(8, 5), borderwidth=0)
        style.map("TButton", background=[("active", "#b3d5d3")])
        style.configure("Accent.TButton", background=sea, foreground="white")
        style.map("Accent.TButton", background=[("active", "#124f55")])
        style.configure(
            "Treeview", rowheight=23, background="white", fieldbackground="white", borderwidth=0
        )
        style.configure(
            "Treeview.Heading", background="#dae8eb", font=("DejaVu Sans", 10, "bold"), padding=5
        )
        style.map("Treeview", background=[("selected", sea)])
        root.geometry("1100x760")
        root.minsize(1000, 740)
        top = tk.Frame(root, bg="#102d40", padx=20, pady=14)
        top.pack(fill="x")

        def banner(text, side):
            tk.Label(top, text=text, font=("DejaVu Sans", 13, "bold"), fg="white", bg="#102d40").pack(
                side=side
            )

        banner("OpenWeld   /   T30     •     SIMULATION ONLY", "left")
        if demo:
            self.identity = ttk.Combobox(top, values=ROLES, state="readonly", width=14)
            self.identity.current(0)
            self.identity.pack(side="right")
            self.identity.bind("<<ComboboxSelected>>", lambda _: self.change())
            banner("Temporary demo     ", "right")
        else:
            banner(f"{desk.user}    /    {desk.role}", "right")
        self.status = tk.StringVar(value="Local review only. No machine connection.")
        tk.Label(
            root,
            textvariable=self.status,
            anchor="w",
            bg="#dcebe9",
            fg="#053e40",
            padx=18,
            pady=10,
            wraplength=950,
        ).pack(side="bottom", fill="x")
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(expand=True, fill="both", padx=14, pady=14)
        jobs, teach, history = [
            self.tab(x) for x in ("Jobs and trials", "Teach and calibration", "History and service")
        ]
        left = ttk.Frame(jobs, padding=10)
        left.pack(side="left", fill="both")
        right = ttk.Frame(jobs, padding=10)
        right.pack(side="right", fill="both", expand=True)
        self.name = self.field(left, "Job name", "T30-demo")
        self.mode = self.field(left, "Profile", STREAM, MODES)
        self.job = self.field(left, "Virtual job number", "427")
        self.seed = self.field(left, "Synthetic seed", "0")
        self.order = self.field(left, "Word order", "little", ["little", "big"])
        self.mode.bind("<<ComboboxSelected>>", lambda _: self.scenarios())
        self.button(left, "Save new revision", self.save)
        self.button(left, "Review selected revision", self.approve)
        self.part = self.field(left, "Workpiece ID", "DEMO-001")
        self.case = self.field(left, "Fault injection", "normal", tuple(EXPECTED))
        self.button(left, "Run simulation", self.execute)
        self.button(
            left,
            "Open recorded 3D viewer",
            lambda: webbrowser.open((OUT.parent / "digital/twin.html").as_uri()),
        )
        ttk.Label(right, text="Revision register", font=("DejaVu Sans", 14, "bold")).pack(anchor="w")
        self.table = self.tree(right, ("Job", "Revision", "Profile", "Author", "Reviewer"), 8)
        self.table.bind("<<TreeviewSelect>>", lambda _: self.select())
        self.info = tk.Text(
            right,
            height=12,
            wrap="word",
            font=("DejaVu Sans Mono", 10),
            bg="#f6fafb",
            relief="flat",
            padx=12,
            pady=10,
            state="disabled",
        )
        self.info.pack(fill="both", expand=True, pady=10)
        ttk.Label(
            teach,
            text="Virtual points   •   These annotations do not modify the tracking trajectory.",
            font=("DejaVu Sans", 12, "bold"),
        ).pack(anchor="w")
        self.display = tk.StringVar()
        ttk.Label(teach, textvariable=self.display, font=("DejaVu Sans Mono", 14)).pack(
            anchor="w", pady=8
        )
        jog = ttk.Frame(teach)
        jog.pack(fill="x")
        self.step = ttk.Combobox(jog, values=(0.1, 1, 5, 10), state="readonly", width=6)
        self.step.current(1)
        self.step.pack(side="left")
        for a, k in enumerate("XYZ"):
            for sign in (-1, 1):
                self.button(
                    jog,
                    k + ("−" if sign < 0 else "+"),
                    lambda a=a, sign=sign: self.move(a, sign),
                    "left",
                )
        self.button(jog, "Record", self.record, "left")
        self.button(jog, "Clear", self.clear, "left")
        self.graph = tk.Canvas(teach, height=148, background="#15364a", highlightthickness=0)
        self.graph.pack(fill="x", pady=(10, 0))
        self.graph.bind("<Configure>", lambda _: self.plot_points())
        self.graph.bind("<Button-1>", lambda e: self.action(lambda: self.pick(e)))
        self.button(jog, "Undo", self.undo, "left")
        self.pointlist = tk.Listbox(teach, height=3, font=("DejaVu Sans Mono", 11), relief="flat")
        self.pointlist.pack(fill="x", pady=12)
        ttk.Label(
            teach,
            text="1. Load a fiducial file.   2. Inspect fit and withheld errors.   3. Save a new job revision.",
            wraplength=900,
        ).pack(anchor="w")
        cal = ttk.Frame(teach)
        cal.pack(fill="x")
        self.button(cal, "Load reference example", lambda: self.load(OUT / "fiducials.json"), "left")
        self.button(cal, "Load local calibration JSON", self.load, "left")
        self.button(cal, "Inspect residuals", self.inspect, "left")
        self.button(cal, "Remove attachment", self.detach, "left")
        self.sensor = self.field(
            teach, "Sensor XYZ in mm at the current pose (fixed orientation)", "0 0 0"
        )
        self.button(teach, "Record projected annotation", self.project)
        self.fit_text = tk.StringVar()
        ttk.Label(teach, textvariable=self.fit_text, wraplength=900, font=("DejaVu Sans Mono", 10)).pack(
            anchor="w"
        )
        self.stats = tk.StringVar()
        ttk.Label(history, textvariable=self.stats, font=("DejaVu Sans", 13, "bold")).pack(anchor="w")
        self.search = self.field(history, "Filter by user, workpiece, event or status", "")
        self.search.bind("<KeyRelease>", lambda _: self.events())
        self.history = self.tree(history, ("UTC", "User", "Action", "Details"), 11)
        self.note = self.field(history, "Service observation", "")
        self.button(history, "Record service", self.service)
        self.button(history, "Export review JSON", self.export)
        self.button(history, "Refresh register", self.refresh)
        reports = self.tab("Diagnostics")
        row = ttk.Frame(reports)
        row.pack(fill="x")
        self.button(row, "Run summary", self.summary, "left")
        self.button(row, "Compare last two revisions", self.compare, "left")
        self.button(
            row,
            "Tracking dashboard",
            lambda: webbrowser.open((OUT.parent / "product/dashboard.html").as_uri()),
            "left",
        )
        self.button(row, "Inspect recorder trace", self.trace_review, "left")
        row = ttk.Frame(reports)
        row.pack(fill="x")
        self.button(
            row,
            "Joint evidence",
            lambda: webbrowser.open((OUT.parent / "evidence/review.html").as_uri()),
            "left",
        )
        self.button(
            row,
            "Engineering holds",
            lambda: webbrowser.open((OUT.parent / "production/review.html").as_uri()),
            "left",
        )
        self.button(
            row,
            "Virtual cell",
            lambda: webbrowser.open((OUT.parent / "twin/review.html").as_uri()),
            "left",
        )
        self.scope = tk.Canvas(reports, height=252, bg="#102d40", highlightthickness=0)
        self.scope.bind("<Configure>", lambda _: self.draw_scope())
        self.trace = None
        self.summary_text = tk.Text(
            reports, wrap="word", font=("DejaVu Sans Mono", 11), state="disabled"
        )
        self.summary_text.pack(expand=True, fill="both", pady=12)
        self.panel = RunPanel(self, self.tab("Run review"))
        self.refresh()
        self.show_points()
        self.describe(
            "Select a job to inspect it.\n\nIn the temporary demo, save a draft as designer. Switch to reviewer and review it. Then switch to operator and run a simulation.\n\nAll job numbers and faults are virtual. Export the history before closing a temporary demo."
        )

    def draw_scope(self):
        c = self.scope
        c.delete("all")
        if not self.trace:
            return
        tail = self.trace["tail"]
        x0, x1 = 92, max(210, c.winfo_width() - 26)
        a, b = tail[0][0], tail[-1][0]

        def x(t):
            return x0 + (x1 - x0) * (t - a) / max(b - a, 1)

        c.create_text(
            16,
            18,
            anchor="w",
            fill="white",
            font=("DejaVu Sans", 11, "bold"),
            text=f"{self.trace['state'].upper()}    /    {self.trace['captured_frames']} frames    /    last {len(tail)} changes",
        )
        c.create_text(
            x1,
            18,
            anchor="e",
            fill="#b1d3d5",
            text=f"5 MHz    ·    ticks {a} to {b}    ·    {(b - a) / 5:.1f} µs",
        )
        for bit, name in enumerate(
            ("X A", "X B", "Y1 A", "Y1 B", "Y2 A", "Y2 B", "Z A", "Z B", "Strobe", "Window", "Valid")
        ):
            y = 48 + 19 * bit
            color = "#ebb45e" if bit == 8 else "#72e0d1"
            c.create_text(16, y - 5, text=name, anchor="w", fill="white")
            c.create_line(x0, y, x1, y, fill="#315363")
            previous, last = a, y
            for j, (tick, word) in enumerate(tail):
                level = y - 10 * ((word >> bit) & 1)
                if j:
                    c.create_line(x(previous), last, x(tick), last, x(tick), level, fill=color, width=2)
                previous, last = tick, level
            c.create_oval(x1 - 2, level - 2, x1 + 2, level + 2, fill=color, outline=color)
        for t in {v["strobe_tick"] for v in self.trace["adjacent_edges"]}:
            c.create_line(x(t), 32, x(t), 245, fill="#ff916f", dash=(4, 3), width=2)

    def show_report(self, data):
        self.trace = None
        self.scope.pack_forget()
        self.summary_text.configure(state="normal")
        self.summary_text.delete("1.0", "end")
        self.summary_text.insert("end", json.dumps(data, indent=2, ensure_ascii=False))
        self.summary_text.configure(state="disabled")

    def trace_review(self):
        from openweld.tracking.trace import parse

        path = filedialog.askopenfilename(filetypes=[("OWTRACE1 recorder", "*.owtrace")])
        if not path:
            return
        self.show_report({"status": "No verified trace"})
        with Path(path).open() as stream:
            record = parse(stream)
        advice = {
            "ambiguous": "Compare strobe and encoder timestamps in the adjacent edge list.",
            "cadence": "Check missing or delayed bursts and the gate timeout.",
            "width": "Check for a stuck strobe and compare pulse width.",
            "overrun": "Inspect DMA service and event backlog.",
            "done": "Compare the full capture log with the optical receipt IDs.",
        }
        self.show_report(
            {
                "file": Path(path).name,
                "state": record["state"],
                "review": advice.get(record["state"], "Retain the complete failed capture for review."),
                "adjacent_edges": record["adjacent_edges"],
                **record,
            }
        )
        if record["tail"]:
            self.trace = record
            self.scope.pack(before=self.summary_text, fill="x", pady=(10, 0))
            self.draw_scope()
        self.status.set("Read-only recorder review · No restart or motion")

    def summary(self):
        from tools.desk_report import report

        self.show_report(report(self.desk.db))

    def compare(self):
        key = self.selected()
        rows = self.desk.recipes()
        name = next(r["name"] for r in rows if r["id"] == key)
        recent = [r for r in rows if r["name"] == name][:2]
        if len(recent) != 2:
            raise ValueError("This job needs two revisions to compare")
        new, old = [json.loads(r["content"]) for r in recent]
        self.show_report(
            {
                "job": name,
                "revisions": [r["rev"] for r in reversed(recent)],
                "changes": {
                    k: {"previous": old.get(k), "latest": new.get(k)}
                    for k in sorted(old.keys() | new.keys())
                    if old.get(k) != new.get(k)
                },
            }
        )

    def tab(self, title):
        frame = ttk.Frame(self.tabs, padding=14)
        self.tabs.add(frame, text=title)
        return frame

    def button(self, parent, text, callback, side="top"):
        ttk.Button(
            parent,
            text=text,
            style="Accent.TButton" if text == "Run simulation" else "TButton",
            width=7 if side == "left" and len(text) <= 6 else None,
            command=lambda: self.action(callback),
        ).pack(side=side, fill="x", pady=3)

    def action(self, callback):
        try:
            callback()
        except (
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            RuntimeError,
            sqlite3.Error,
            OSError,
            subprocess.SubprocessError,
        ) as e:
            self.status.set(f"Blocked · {e}")

    def field(self, parent, label, value, options=None):
        ttk.Label(parent, text=label).pack(anchor="w", pady=(4, 0))
        w = ttk.Combobox(parent, values=options, state="readonly") if options else ttk.Entry(parent)
        if options:
            w.set(value)
        else:
            w.insert(0, value)
        w.pack(fill="x", pady=3)
        return w

    def tree(self, parent, names, height):
        t = ttk.Treeview(parent, columns=names, show="headings", height=height, selectmode="browse")
        for n in names:
            t.heading(n, text=n)
            t.column(n, width=420 if n == "Details" else 140, stretch=True)
        t.pack(fill="x", pady=6)
        return t

    def change(self):
        role = self.identity.get()
        self.desk.user, self.desk.role = "demo-" + role, role
        self.status.set("Demo identity · " + role)

    def describe(self, text):
        self.info.configure(state="normal")
        self.info.delete("1.0", "end")
        self.info.insert("end", text)
        self.info.configure(state="disabled")

    def refresh(self, key=None):
        self.table.delete(*self.table.get_children())
        for row in self.desk.recipes():
            job = json.loads(row["content"])
            self.table.insert(
                "",
                "end",
                iid=str(row["id"]),
                values=(row["name"], row["rev"], job["mode"], row["author"], row["reviewer"] or "Draft"),
            )
        if key:
            self.table.selection_set(str(key))
        self.events()

    def scenarios(self):
        self.case.configure(values=tuple(scenarios(self.mode.get())))
        self.case.set("normal")

    def selected(self):
        if not self.table.selection():
            raise ValueError("select a revision")
        return int(self.table.selection()[0])

    def select(self):
        if not self.table.selection():
            return
        r = next(r for r in self.desk.recipes() if r["id"] == self.selected())
        v = json.loads(r["content"])
        for entry, value in ((self.name, r["name"]), (self.job, v["job"]), (self.seed, v["seed"])):
            entry.delete(0, "end")
            entry.insert(0, value)
        self.mode.set(v["mode"])
        self.order.set("big" if v["big"] else "little")
        self.scenarios()
        self.data = v["fiducials"]
        self.points = v["points"]
        self.pose = list(self.points[-1] if self.points else HOME)
        self.fit_text.set(self.fit_summary(v["fit"]) if self.data else "No calibration attached")
        self.show_points()
        self.describe(
            f"{r['name']}    /    revision {r['rev']}    /    {v['mode']}\n\nJob {v['job']}   ·   Seed {v['seed']}   ·   {self.order.get()} endian\nAuthor {r['author']}   ·   Reviewer {r['reviewer'] or 'pending'}\nVirtual annotations {len(self.points)}   ·   Calibration {bool(self.data)}\n\n{r['digest']}\n\nReview and run use this saved revision. Save any edits as a new revision first."
        )

    def save(self):
        key = self.desk.save(
            self.name.get(),
            self.mode.get(),
            int(self.job.get()),
            int(self.seed.get()),
            self.order.get() == "big",
            self.points,
            self.data,
        )
        self.refresh(key)
        self.status.set("Draft saved. A separate reviewer is required.")

    def approve(self):
        key = self.selected()
        self.desk.approve(key)
        self.refresh(key)
        self.status.set("Reviewed for simulation only.")

    def execute(self):
        key, status, r = self.desk.execute(self.selected(), self.part.get(), self.case.get())
        self.events()
        self.status.set(f"Trial {key} · {status}")
        detail = [
            f"Run {key}    /    {status.upper()}    /    {self.case.get()}",
            f"Workpiece {self.part.get()}    ·    Revision ID {self.selected()}",
            "",
        ]
        if "ack" in r:
            detail.extend(
                [
                    f"Profiles acknowledged    {r['ack']} / 95",
                    f"Accepted targets         {r['targets']}",
                    f"Motion / PLC fault       {r['motion_fault']} / {r['plc_fault']}",
                    f"Peak virtual Y skew      {r['peak_skew_mm']:.3f} mm",
                ]
            )
            if r.get("peak_yz_mm"):
                dy, dz = r["peak_yz_mm"]
                detail.append(f"Peak simulated error     Y {dy:.4f} mm    Z {dz:.4f} mm")
        elif "frames" in r:
            detail.extend(
                [
                    f"Bursts acknowledged      {r['frames']} / 95",
                    f"Reference sections       {r['section_sizes']}",
                    f"PLC fault                {r['fault']}",
                    f"Simulated elapsed time   {r['elapsed_ms'] / 1000:.3f} s",
                ]
            )
            if not r["fault"]:
                detail.append(f"Peak follow residual     {r['peak_follow_mm']:.5f} mm")
            if "peak_station_mm" in r:
                dy, dz = r["peak_station_mm"]
                detail.append(f"Peak station error       Y {dy:.4f} mm    Z {dz:.4f} mm")
        elif "accepted_targets" in r:
            detail.extend(
                [
                    f"Accepted targets         {r['accepted_targets']}",
                    f"PLC fault                {r['fault']}",
                ]
            )
        if r.get("phases"):
            detail.extend(["", "PLC phases     " + "  →  ".join(str(p[1]) for p in r["phases"])])
        detail.append(r.get("reason") or r.get("rejection") or "")
        self.describe("\n".join(detail))

    def move(self, a, sign):
        p = self.pose.copy()
        p[a] = round(p[a] + float(self.step.get()) * sign, 3)
        teaching([p])
        self.pose = p
        self.show_points()

    def record(self):
        self.desk.require("designer")
        teaching(self.points + [self.pose])
        self.points.append(self.pose.copy())
        self.show_points()

    def clear(self):
        self.points = []
        self.pose = list(HOME)
        self.show_points()

    def undo(self):
        self.desk.require("designer")
        if self.points:
            self.points.pop()
        self.pose = list(self.points[-1] if self.points else HOME)
        self.show_points()

    def pick(self, event):
        self.desk.require("designer")
        w = self.graph.winfo_width()
        if not (32 <= event.x <= w - 32 and 34 <= event.y <= 124):
            return
        pos = [
            round(75 + (event.x - 32) * 175 / (w - 64), 3),
            round(295 - (event.y - 34) / 9, 3),
            self.pose[2],
        ]
        teaching(self.points + [pos])
        self.pose = pos
        self.show_points()

    def plot_points(self):
        c = self.graph
        w = c.winfo_width()
        if w < 100:
            return
        c.delete("all")
        c.create_text(
            32,
            16,
            text="Plan view   /   Click to position X and Y, jog Z, then record. Axes scaled independently.",
            anchor="w",
            fill="white",
        )
        c.create_rectangle(32, 34, w - 32, 124, outline="#8db5c4")
        for y in (285, 290, 295):
            cy = 34 + (295 - y) * 9
            c.create_text(15, cy, text=str(y), fill="#aac9d3")
        for x in range(75, 251, 25):
            cx = 32 + (x - 75) * (w - 64) / 175
            c.create_text(cx, 136, text=str(x), fill="#aac9d3")
            c.create_line(cx, 35, cx, 123, fill="#36566b")
        last = None
        for i, (x, y, _) in enumerate([*self.points, self.pose]):
            u, v = 32 + (x - 75) * (w - 64) / 175, 34 + (295 - y) * 9
            ink = "#ffc36e" if i == len(self.points) else "#68e6d3"
            if last:
                c.create_line(*last, u, v, fill=ink, width=2)
            c.create_oval(u - 4, v - 4, u + 4, v + 4, fill=ink, outline="")
            last = (u, v)

    def show_points(self):
        self.plot_points()
        self.display.set("   ".join(f"{k}  {v:7.3f} mm" for k, v in zip("XYZ", self.pose, strict=True)))
        self.pointlist.delete(0, "end")
        for j, p in enumerate(self.points):
            self.pointlist.insert("end", f"{j + 1:03}    {p}")

    @staticmethod
    def fit_summary(fit):
        return f"{fit['serial']}    Fit peak {fit['fit_peak_mm']:.5f} mm    Check peak {fit['check_peak_mm']:.5f} mm"

    def load(self, path=None):
        if not path:
            selected = filedialog.askopenfilename(filetypes=[("Fiducials", "*.json")])
            if not selected:
                return
            path = Path(selected)
        data = json.loads(path.read_text())
        fit = calibrate(data)
        self.data = data
        self.fit_text.set(self.fit_summary(fit))
        self.status.set("Review only. Calibration is attached when a new revision is saved.")

    def project(self):
        self.desk.require("designer")
        if not self.data:
            raise ValueError("Load a calibration first")
        point = project_sensor(self.pose, [float(v) for v in self.sensor.get().split()], self.data)
        teaching(self.points + [point])
        self.points.append(point)
        self.show_points()
        self.status.set(f"Projected annotation {point} mm. Virtual carriage pose unchanged.")

    def detach(self):
        self.data = None
        self.fit_text.set("No calibration attached")

    def inspect(self):
        if not self.data:
            raise ValueError("load a fiducial file first")
        import numpy as np

        fit = calibrate(self.data)
        win = tk.Toplevel(self.root)
        win.title("Calibration review")
        label = ttk.Label(win, text=self.fit_summary(fit), padding=14)
        label.pack()
        table = self.tree(win, ("Set", "Point", "X error", "Y error", "Z error", "Norm (mm)"), 12)
        m = np.asarray(fit["sensor_to_tool"])
        for group in ("fit", "check"):
            for i, pt in enumerate(self.data[group], 1):
                error = (m @ [*pt[:3], 1])[:3] - pt[3:]
                table.insert(
                    "", "end", values=(group, i, *[f"{v:.5f}" for v in [*error, np.linalg.norm(error)]])
                )
        scroll = ttk.Scrollbar(win, orient="vertical", command=table.yview)
        table.pack_forget()
        scroll.pack(side="right", fill="y")
        table.pack(fill="both", expand=True)
        table.configure(yscrollcommand=scroll.set)
        self.button(win, "Close review", win.destroy)

    def events(self):
        snap = self.desk.snapshot()
        self.panel.update(snap["runs"])
        self.stats.set(
            f"{len(snap['runs'])} trials     /     {snap['alarms']} alarms     /     {snap['since_service']} trials since service"
        )
        self.history.delete(*self.history.get_children())
        for event in snap["history"]:
            if self.search.get().lower() in encode(event).lower():
                self.history.insert(
                    "", "end", values=tuple(event[k] for k in ("created", "who", "action", "detail"))
                )

    def service(self):
        self.desk.service(self.note.get())
        self.note.delete(0, "end")
        self.events()

    def export(self):
        name = filedialog.asksaveasfilename(defaultextension=".json")
        if name:
            with Path(name).open("x") as f:
                json.dump(self.desk.snapshot(), f, indent=2)
            self.status.set("Review saved.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path)
    p.add_argument("--roles", type=Path)
    opt = p.parse_args()
    if bool(opt.db) != bool(opt.roles):
        p.error("provide both --db and --roles or neither for demo")
    who = policy_identity(opt.roles) if opt.roles else ("demo-designer", "designer")
    desk = Desk(opt.db or ":memory:", *who, policy=opt.roles)
    root = tk.Tk()
    try:
        Window(root, desk, not opt.db)
        root.mainloop()
    finally:
        desk.db.close()
