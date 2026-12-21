"""Derive a mesh-free MuJoCo model from the vendored PAROL6 MJCF.

The upstream MJCF (CC-BY-4.0, Source Robotics) references ~24 MB of STL
meshes that are only needed for pictures.  Its inertials, joint armature,
damping, friction and actuator force ranges are explicit, so dropping the
mesh geoms leaves the dynamics untouched.  Run:

    python tools/make_dynamics_model.py

Output: third_party/parol6_description/parol6_dynamics.xml
"""
from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "third_party" / "parol6_description" / "parol6_flange_mjcf.xml"
DST = ROOT / "third_party" / "parol6_description" / "parol6_dynamics.xml"

HEADER = (
    "<!-- Derived from PAROL6 model by Source Robotics, "
    "https://github.com/Source-Robotics/robot_descriptions (v3.1.0, 6b1c1de), "
    "CC BY 4.0. Changes: mesh assets and mesh geoms removed by "
    "tools/make_dynamics_model.py; a 'tool' body hook added at the flange. -->\n"
)


def main() -> int:
    tree = ET.parse(SRC)
    root = tree.getroot()
    asset = root.find("asset")
    if asset is not None:
        root.remove(asset)
    for parent in root.iter():
        for g in list(parent.findall("geom")):
            if g.get("type") == "mesh":
                parent.remove(g)
    # hook for the welding tool: an empty body at the flange frame
    for b in root.iter("body"):
        if b.get("name") == "flange":
            ET.SubElement(b, "body", {"name": "tool_mount"})
            break
    compiler = root.find("compiler")
    if compiler is not None and "meshdir" in compiler.attrib:
        del compiler.attrib["meshdir"]
    ET.indent(tree, space="  ")
    DST.write_text(HEADER + ET.tostring(root, encoding="unicode") + "\n")
    print(f"wrote {DST.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
