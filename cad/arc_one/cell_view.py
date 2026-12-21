"""Generate the review rendering from the engineering geometry (requires VTK)."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path
from zipfile import ZipFile

import cadquery as cq
import vtk

from .cell import OUT, cabinet, head
from .mount import ARC


def show():
    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(True)
    window.SetSize(1760, 1160)
    window.SetNumberOfLayers(2)
    bg = vtk.vtkRenderer()
    bg.SetBackground(0.95, 0.965, 0.977)
    window.AddRenderer(bg)

    def label(x, y, msg, size=20, color=(0.06, 0.16, 0.22)):
        a = vtk.vtkTextActor()
        a.SetInput(msg)
        a.SetDisplayPosition(x, y)
        f = a.GetTextProperty()
        f.SetFontSize(size)
        f.SetColor(*color)
        bg.AddActor(a)

    def scene(view, eye, center, scale):
        r = vtk.vtkRenderer()
        r.SetLayer(1)
        r.SetViewport(*view)
        window.AddRenderer(r)
        cam = r.GetActiveCamera()
        cam.SetPosition(*eye)
        cam.SetViewUp(0, 1, 0)
        cam.SetFocalPoint(*center)
        cam.ParallelProjectionOn()
        cam.SetParallelScale(scale)
        return r

    def add(r, shape, rgb, opacity=1):
        m = vtk.vtkPolyDataMapper()
        m.SetInputData(shape.toVtkPolyData(tolerance=0.35, angularTolerance=0.28))
        m.ScalarVisibilityOff()
        a = vtk.vtkActor()
        a.SetMapper(m)
        prop = a.GetProperty()
        prop.SetColor(*rgb)
        prop.SetAmbient(0.32)
        prop.SetDiffuse(0.68)
        prop.SetOpacity(opacity)
        r.AddActor(a)

    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "arc.step"
        with ZipFile(ARC) as z:
            path.write_bytes(z.read("ArcOne Full Assembly.STEP"))
        old = cq.importers.importStep(str(path)).val().Solids()
    main = scene((0.012, 0.12, 0.655, 0.87), (2350, 1400, 3980), (855, 792, -390), 1080)
    close = scene((0.659, 0.52, 0.985, 0.866), (293, 221, 644), (88, 130, 0), 110)
    front = scene((0.66, 0.08, 0.985, 0.462), (1590, 660, 1500), (1590, 660, -700), 665)
    blue = (0.12, 0.41, 0.58)
    light = (0.56, 0.64, 0.69)
    green = (0.10, 0.66, 0.57)
    gold = (0.99, 0.53, 0.13)
    for ids, col in [
        (
            [
                i
                for i in range(len(old))
                if i not in (1117, 1118, 1119, 1121) and not 820 <= i <= 954 and i < 1238
            ],
            light,
        ),
        (range(820, 955), (0.29, 0.40, 0.48)),
        (range(1238, 1255), (0.24, 0.33, 0.39)),
    ]:
        add(main, cq.Compound.makeCompound([old[i] for i in ids]), col)
    groups = list(cabinet().values()) + list(head(30).values())
    shapes = cq.importers.importStep(str(OUT / "additions.step")).val().Solids()
    assert len(shapes) == len(groups) + 6
    colors = {
        "orange": gold,
        "steelblue": blue,
        "lightgray": light,
        "slategray": (0.31, 0.42, 0.53),
        "gray": (0.31, 0.38, 0.42),
        "turquoise": green,
        "lightblue": (0.32, 0.68, 0.89),
    }
    for i, part in enumerate(shapes):
        col = colors[groups[i][1]] if i < len(groups) else green
        add(main, part, col)
        if i < len(cabinet()):
            add(front, part, col)
    for p, c in head(30).values():
        add(close, p, colors[c], 0.55 if c == "lightblue" else 1)
    for i in (1250, 1251, 1252, 1253, 1254):
        from .mount import ORIGIN

        add(close, old[i].translate(tuple(-a for a in ORIGIN)), (0.33, 0.40, 0.46))
    for r in (main, close, front):
        r.ResetCameraClippingRange()
    label(45, 1090, "OPENWELD      /      Integrated cell study     +     Arc One", 38)
    label(
        46,
        1042,
        "Engineering review     |     Fixed 30 mm lead pose     |     Outer panels hidden for visibility",
        22,
    )
    label(1165, 1014, "01     Sensor, shield and air knife", 23)
    label(1165, 550, "02     Cabinet space reservations", 23)
    label(
        45,
        97,
        "1,257 original solid instances     /     36 additions     /     1,293 on STEP re-import",
        22,
    )
    label(
        45,
        44,
        "Concept only. Cable corridors and component boxes represent space reservations. Fasteners, guard performance and full travel are unverified.",
        18,
    )
    window.Render()
    buf = vtk.vtkWindowToImageFilter()
    buf.SetInput(window)
    buf.Update()
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(str(OUT / "assembly.png"))
    writer.SetInputConnection(buf.GetOutputPort())
    writer.Write()


if __name__ == "__main__":
    show()
