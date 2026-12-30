"""Write the LinuxCNC configuration from the machine file.

The simulation and the real gantry get the same INI and the same core.hal. Only
the driver HAL file differs, plus the step and encoder scales it needs.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import shutil
from pathlib import Path

from ..machine import Machine

HAL = Path(__file__).resolve().parents[2] / "motion/gantry"
JOINTS = ("X", "Y", "Y", "Z")
SWITCH_GAP = 1.0  # mm from the travel limit to the home switch. Survey on the real machine.


def ini(machine: Machine, display: str, hardware: bool = False) -> str:
    m, t = machine, machine.tracking
    if hardware:
        missing = [k for k in ("axes", "screws", "stops") if k in m.unconfirmed()]
        if missing:
            raise ValueError(f"not measured on the real machine yet: {', '.join(missing)}")
    fastest = max(a.speed for a in m.axes.values())
    out = [
        "# Written by OpenWeld from the machine file. Do not edit.",
        "[EMC]\nVERSION = 1.1\nMACHINE = " + m.name + "\nDEBUG = 0",
        f"[DISPLAY]\nDISPLAY = {display}\nCYCLE_TIME = 0.1",
        "[TASK]\nTASK = milltask\nCYCLE_TIME = 0.005",
        "[RS274NGC]\nPARAMETER_FILE = gantry.var",
        "[EMCMOT]\nEMCMOT = motmod\nCOMM_TIMEOUT = 1.0\nSERVO_PERIOD = 1000000",
        "[EMCIO]\nEMCIO = io\nCYCLE_TIME = 0.1\nTOOL_TABLE = gantry.tbl",
        f"[HAL]\nHALFILE = core.hal\nHALFILE = {'mesa' if hardware else 'sim'}.hal",
        "[KINS]\nKINEMATICS = trivkins coordinates=xyyz kinstype=BOTH\nJOINTS = 4",
        "[TRAJ]\nCOORDINATES = X Y Y Z\nLINEAR_UNITS = mm\nANGULAR_UNITS = degree\n"
        f"DEFAULT_LINEAR_VELOCITY = 5\nMAX_LINEAR_VELOCITY = {fastest}\n"
        f"MAX_LINEAR_ACCELERATION = {max(a.accel for a in m.axes.values())}",
        f"[SEAM]\nMAX_Y = {t.max_y_mm}\nMAX_Z = {t.max_z_mm}\nMAX_SLOPE = {t.max_slope}\nMAX_SPACING = 1.5\n"
        f"GUARD = {t.guard_mm}\nMAX_LAG = {t.lag_mm}\nHOST_TICKS = {int(t.host_timeout_ms)}",
    ]
    if hardware:
        out.append(f"[HOSTMOT2]\nDRIVER = hm2_eth\nBOARD_IP = {m.drives['board_ip']}")
    for k in "XYZ":
        a = m.axes[k]
        text = f"[AXIS_{k}]\nMIN_LIMIT = {a.min}\nMAX_LIMIT = {a.max}\nMAX_VELOCITY = {a.speed}\nMAX_ACCELERATION = {a.accel}"
        if m.offset_ratio(k):
            text += f"\nOFFSET_AV_RATIO = {m.offset_ratio(k):.4f}"
        out.append(text)
    for j, k in enumerate(JOINTS):
        a, up = m.axes[k], k == "Z"  # Z homes upwards, away from the work
        sign, home = (1, a.max) if up else (-1, a.min)
        text = (
            f"[JOINT_{j}]\nTYPE = LINEAR\nMIN_LIMIT = {a.min - 0.01}\nMAX_LIMIT = {a.max + 0.01}\nMAX_VELOCITY = {a.speed}\n"
            f"MAX_ACCELERATION = {a.accel}\nFERROR = {0.2 + 0.02 * a.speed}\nMIN_FERROR = 0.2\nHOME = {home - sign}\nHOME_OFFSET = {home + sign * SWITCH_GAP}\n"
            f"HOME_SEARCH_VEL = {sign * 5}\nHOME_LATCH_VEL = {-sign * 1}\nHOME_FINAL_VEL = 5\n"
            f"HOME_SEQUENCE = {({'Z': 0, 'X': 1}).get(k, -2)}"
        )
        if hardware:
            text += (
                f"\nSTEP_SCALE = {m.drives['steps_per_rev'] / m.screw_lead_mm}\nENCODER_SCALE = {m.drives['encoder_counts_per_mm']}\n"
                f"STEPGEN_MAX_VEL = {a.speed * 1.25}\nSTEPGEN_MAX_ACC = {a.accel * 1.5}\n"
                "DIRSETUP = 5000\nDIRHOLD = 5000\nSTEPLEN = 5000\nSTEPSPACE = 5000\nP = 20\nFF1 = 1"
            )
        out.append(text)
    return "\n\n".join(out) + "\n"


def write(machine: Machine, folder: Path, display: str, hardware: bool = False) -> Path:
    """Create a ready-to-start configuration folder. Returns the INI file."""
    text = ini(machine, display, hardware)
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("core.hal", "mesa.hal" if hardware else "sim.hal"):
        shutil.copyfile(HAL / name, folder / name)
    (folder / "gantry.tbl").write_text("T1 P1 ; torch\n")
    (folder / "gantry.ini").write_text(text)
    return folder / "gantry.ini"
