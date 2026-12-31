"""Shaded pictures of the design. Needs a display: `xvfb-run -a python -m cad.gantry view`."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from pathlib import Path

import numpy as np
import vtk
from cadquery import Color
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

from openweld.machine import load_machine

from . import assembly, fixture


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


SMALL = ("Screw", "Nut", "Tee Nut", "Washer", "Hex", "Spacer - M3")  # too small to see


def scene(name):
    new = assembly.new_items()
    old = [i for i in assembly.original_items() if not i.ref.split(" ", 1)[1].startswith(SMALL)]
    if name == "head":
        return dict(items=[i for i in new if i.group == "XYZ" and "Z" not in i.ref], view=(0.9, -1.2, 0.5))
    if name == "weld":
        fix = {i.ref for i in fixture.items()}
        near = [i for i in new if i.ref in fix or (i.group == "XYZ" and "Z" not in i.ref)]
        return dict(items=assembly.posed(near, pose()), view=(0.8, -1.2, 0.45))
    if name == "machine":
        frame = ("Top V-Slot", "Middle V-Slot", "Bottom V-Slot", "V-Slot 40x40x1600")
        inside = [i for i in new if not i.ref.startswith(("G0", "door", "feeder", "filter", "hinge"))]
        inside += [i for i in old if not any(k in i.ref for k in frame)]
        return dict(items=assembly.posed(inside, pose()), view=(0.8, -1.3, 0.55))
    if name == "enclosure":
        return dict(items=assembly.posed(new + old, pose()), view=(0.7, -1.4, 0.5), clear=("filter",))
    raise ValueError(name)


SCENES = ("head", "weld", "machine", "enclosure")


def draw(names, out: Path):
    load_machine()  # fail early on a bad machine file
    out.mkdir(parents=True, exist_ok=True)
    for name in names:
        picture(path=out / f"{name}.png", **scene(name))
