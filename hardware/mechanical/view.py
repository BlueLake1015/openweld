"""Shaded pictures of the design. Needs a display: `xvfb-run -a python -m hardware.mechanical view`."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from pathlib import Path

import numpy as np
import vtk
from cadquery import Color
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

from openweld.machine import load_machine

from . import assembly, base, chains, fixture, routing
from .part import Item


def _mesh(shape):
    points, triangles = shape.tessellate(0.8, 0.6)
    xyz = np.array([p.toTuple() for p in points])
    cells = np.column_stack([np.full(len(triangles), 3), np.array(triangles)]).astype(np.int64)
    pts, polys, data = vtk.vtkPoints(), vtk.vtkCellArray(), vtk.vtkPolyData()
    pts.SetData(numpy_to_vtk(xyz, deep=True))
    polys.SetCells(len(triangles), numpy_to_vtkIdTypeArray(cells.ravel(), deep=True))
    data.SetPoints(pts)
    data.SetPolys(polys)
    return data


def picture(items, path: Path, view, size=(1400, 1050), zoom=1.0, clear=()):
    """view: direction from the subject to the camera. clear: refs drawn see-through."""
    scene = vtk.vtkRenderer()
    scene.SetBackground(1, 1, 1)
    merged: dict = {}
    for it in items:
        see = 0.25 if any(it.ref.startswith(c) for c in clear) else 1.0
        merged.setdefault((it.color, see), vtk.vtkAppendPolyData()).AddInputData(_mesh(it.shape))
    for (color, see), data in merged.items():
        normals, mapper, actor = vtk.vtkPolyDataNormals(), vtk.vtkPolyDataMapper(), vtk.vtkActor()
        normals.SetInputConnection(data.GetOutputPort())
        normals.SetFeatureAngle(30)
        mapper.SetInputConnection(normals.GetOutputPort())
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(*Color(color).toTuple()[:3])
        actor.GetProperty().SetOpacity(see)
        scene.AddActor(actor)
    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.SetMultiSamples(8)
    window.SetSize(*size)
    window.AddRenderer(scene)
    camera = scene.GetActiveCamera()
    camera.ParallelProjectionOn()
    camera.SetPosition(*view)
    camera.SetViewUp(0, 0, 1)
    scene.ResetCamera()
    camera.Zoom(zoom)
    window.Render()
    grab, writer = vtk.vtkWindowToImageFilter(), vtk.vtkPNGWriter()
    grab.SetInput(window)
    writer.SetFileName(str(path))
    writer.SetInputConnection(grab.GetOutputPort())
    writer.Write()


def pose():
    x, y, z = fixture.job_origin()
    return x + 50, y, z + 10


def cables(at, skip=()):
    """Chains and bundles at a pose, already in fixed coordinates."""
    out = [Item(f"chain {k}", s, "fixed", "gray30") for k, s in chains.posed(at).items()]
    return out + assembly.posed([i for i in routing.items() if i.ref[6:] not in skip], at)


SMALL = ("Screw", "Nut", "Tee Nut", "Washer", "Hex", "Spacer - M3")  # too small to see


STAGES = {  # what is added in each step of the assembly guide
    "step1": lambda i: i.group == "fixed" and (i.ref.startswith("D02") or (not i.made and i.ref[0] == "A" and not _named(i.ref, _OUTER + _DRIVE))),
    "step2": lambda i: i.group in ("fixed", "Y") and (_named(i.ref, _DRIVE) or i.ref.startswith(("motor", "coupling", "stop Y", "stop X", "D0")) or (i.group == "Y" and i.ref[0] == "A")),
    "step3": lambda i: i.group in ("XY", "XYZ") and (i.ref[0] == "A" or " Z" in i.ref or i.ref.startswith("D0")),
}
_OUTER = ("Top V-Slot", "Middle V-Slot", "Bottom V-Slot", "V-Slot 40x40x1600")
_DRIVE = ("Linear Rail - MGN", "Leadscrew", "Mount Plate", "Collar", "Spacer", "limitSwitch", "earing")


def _named(ref, names):
    return any(n in ref for n in names)


def stage(name, items):
    """Parts of this step in colour, what is already there in light grey."""
    out, names = [], list(STAGES)
    for n in names[: names.index(name) + 1] if name in STAGES else names:
        for i in items:
            if STAGES[n](i) and not any(o.ref == i.ref for o in out):
                fresh = n == name or (name not in STAGES and i.ref.startswith(("D01", "D05", "D06", "D07", "D08")))
                out.append(Item(i.ref, i.shape, i.group, i.color if fresh else "gainsboro", i.kg, i.made))
    return out


def scene(name):
    new = assembly.new_items()
    old = [i for i in assembly.original_items() if not i.ref.split(" ", 1)[1].startswith(SMALL)]
    if name == "head":
        return dict(items=[i for i in new if i.group == "XYZ" and "Z" not in i.ref and i.ref != "D07"], view=(0.9, -1.2, 0.5))
    if name == "weld":
        fix = {i.ref for i in fixture.items()}
        near = [i for i in new if i.ref in fix or (i.group == "XYZ" and "Z" not in i.ref and i.ref != "D07")]
        return dict(items=assembly.posed(near, pose()), view=(0.8, -1.2, 0.45))
    if name == "machine":
        frame = ("Top V-Slot", "Middle V-Slot", "Bottom V-Slot", "V-Slot 40x40x1600")
        inside = [i for i in new if not i.ref.startswith(("G", "door", "feeder", "filter", "hinge"))]
        inside += [i for i in old if not any(k in i.ref for k in frame)]
        inside = [i for i in inside if not i.ref.startswith(OUTSIDE)]
        away = [k for k, r in routing.ROUTES.items() if r.group == "fixed" and k != "return"]
        return dict(items=assembly.posed(inside, pose()) + cables(pose(), away), view=(0.8, -1.3, 0.55))
    if name == "wiring":
        inside = [i for i in new + old if not i.ref.startswith(("G", "door", "feeder", "filter", "hinge", *OUTSIDE)) and "V-Slot 40x40x1600" not in i.ref and "Top" not in i.ref]
        return dict(items=assembly.posed(inside, pose()) + cables(pose(), ("door stop", "light", "roof switches")), view=(-0.75, 1.2, 0.75), clear=("A1121",))
    if name in STAGES:
        at = (200, 200, 160)
        return dict(items=assembly.posed(stage(name, new + old), at), view=(0.8, -1.3, 0.55))
    if name == "step4":
        at = (200, 200, 160)
        return dict(items=assembly.posed(stage(name, new + old), at) + cables(at, routing.ROUTES), view=(0.35, 1.2, 0.6), clear=(f"A{base.BACK_PLATE}",))
    if name == "enclosure":
        return dict(items=assembly.posed(new + old, pose()) + cables(pose()), view=(1.0, -1.1, 0.5), clear=("filter",))
    raise ValueError(name)


OUTSIDE = ("cabinet", "stop b", "stack", "airflow", "gas", "wire feeder", "inlet", "cable entry", "current sensor")
SCENES = ("head", "weld", "machine", "wiring", "enclosure", *STAGES, "step4")


def draw(names, out: Path):
    load_machine()  # fail early on a bad machine file
    out.mkdir(parents=True, exist_ok=True)
    for name in names:
        zoom = 1.0 if name in ("head", "weld", "enclosure") else 1.08
        picture(path=out / f"{name}.png", zoom=zoom, **scene(name))
