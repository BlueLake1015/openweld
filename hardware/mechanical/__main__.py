"""Build and check the mechanical design.

python -m hardware.mechanical check      overlaps, travel, cable chains, cables and flat patterns
python -m hardware.mechanical files      STEP, DXF, drawings, parts and cable lists in hardware/mechanical/out
python -m hardware.mechanical loads      hand calculations: loads.json and fume.json
python -m hardware.mechanical assembly   the whole machine as one STEP file in build/cad
xvfb-run -a python -m hardware.mechanical view [head|weld|machine|wiring|enclosure|step1 ...]
"""

# SPDX-License-Identifier: Apache-2.0
import argparse
import sys

from . import base


def check() -> int:
    from . import assembly, chains, routing
    from . import check as c

    (same, pairs), (near, moving, poses) = c.machine_check()
    welding, transit = c.fixture_check()
    own = c.original_check(c.travel())
    bad = 0
    for title, found in (
        (f"Overlapping parts ({pairs} pairs)", same),
        (f"Closer than {c.GAP:g} mm over the whole travel ({moving} pairs, {poses} positions)", near),
        ("Head to fixture while welding", welding[0]),
        (f"Head to fixture with the wire at Z {c.transit_height():.0f} or higher", transit[0]),
        ("Cable chains to all other parts", c.chain_check()),
        ("Cables and hoses to all other parts", routing.reach_check() or routing.clash_check()),
        ("Cable chains to cables and to each other", routing.chain_check()),
        ("Room and bend radius in the cable chains", chains.fill_check(routing.CABLES)),
        ("Flat patterns", [(p.ref, x) for p in assembly.parts() if p.sheet for x in p.sheet.check()]),
        ("Original parts meeting inside the travel", [o for o in own if not c.known(o)]),
    ):
        print(f"{'FAIL' if found else 'ok  '} {title}")
        for f in found:
            print("      ", *f)
        bad += len(found)
    return 1 if bad else 0


def main() -> int:
    p = argparse.ArgumentParser(prog="python -m hardware.mechanical", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("check", "files", "loads", "assembly", "view"))
    p.add_argument("names", nargs="*")
    a = p.parse_args()
    if a.what == "check":
        return check()
    from . import out

    if a.what == "files":
        out.write()
    elif a.what == "loads":
        out.write_loads()
    elif a.what == "assembly":
        out.write_assembly(base.ROOT / "build/cad/gantry.step")
    else:
        from . import view

        view.draw(a.names or view.SCENES, base.ROOT / "docs/images")
    return 0


if __name__ == "__main__":
    sys.exit(main())
