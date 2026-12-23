"""Read-only, offline checks of supplied vendor files and site review evidence."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from defusedxml import ElementTree as ET

from tools.pilot_cabinet import ROOT

NS = "{http://www.profibus.com/GSDML/2003/11/DeviceProfile}"
SOURCE = ROOT / "integrations/scancontrol/sdk_probe.cpp"
WIDTH = {
    "Integer8": 1,
    "Unsigned8": 1,
    "Integer16": 2,
    "Unsigned16": 2,
    "Integer32": 4,
    "Unsigned32": 4,
    "Float32": 4,
    "Float64": 8,
    "Integer64": 8,
    "Unsigned64": 8,
}


def length(group):
    """Report only directly declared fields with unambiguous byte sizes."""
    if group is None or not len(group):
        return None
    size = 0
    for item in group:
        if item.tag != NS + "DataItem":
            return None
        kind = item.get("DataType")
        if kind == "OctetString":
            field = item.get("Length", "")
            if not re.fullmatch(r"[1-9][0-9]{0,4}", field):
                return None
            size += int(field)
        elif kind in WIDTH and "Length" not in item.attrib:
            size += WIDTH[kind]
        else:
            return None
    return size


def identifier(value):
    if not re.fullmatch(r"(?:0[xX][0-9a-fA-F]{1,4}|[0-9]{1,5})", value):
        raise ValueError("invalid vendor or device ID")
    return int(value, 16 if value.lower().startswith("0x") else 10)


def inspect_gsd(path):
    if path.stat().st_size > 16_000_000:
        raise ValueError("expected individual GSDML file")
    data = path.read_bytes()
    root = ET.fromstring(data, forbid_dtd=True)
    if root.tag != NS + "ISO15745Profile":
        raise ValueError("unsupported GSDML namespace")
    devices = root.findall(f"./{NS}ProfileBody/{NS}DeviceIdentity")
    if len(devices) != 1:
        raise ValueError("need one DeviceIdentity")
    device = devices[0]
    vendor, model = [identifier(device.get(field, "")) for field in ("VendorID", "DeviceID")]
    if (vendor, model) != (0x01B0, 0x0320):
        raise ValueError("different fieldbus identity")
    daps = root.findall(".//" + NS + "DeviceAccessPointItem")
    if not daps:
        raise ValueError("missing access point")
    stations = [
        {"id": d.get("ID"), "ident": d.get("ModuleIdentNumber"), "dns_name": d.get("DNS_CompatibleName")}
        for d in daps
    ]
    layouts = []
    for item in root.iter():
        ios = item.findall(NS + "IOData")
        for io in ios:
            sizes = []
            for direction in ("Input", "Output"):
                groups = io.findall(NS + direction)
                sizes.append(length(groups[0]) if len(groups) == 1 else None)
            layouts.append(
                {
                    "id": item.get("ID"),
                    "input_bytes": sizes[0],
                    "output_bytes": sizes[1],
                    "same_block_40_each": sizes == [40, 40],
                }
            )
    return {
        "machine_release": False,
        "status": "identity only",
        "sha256": hashlib.sha256(data).hexdigest(),
        "vendor_id": vendor,
        "device_id": model,
        "access_points": stations,
        "blocks": layouts,
        "configuration_verified": False,
    }


def probe():
    """Only for a locally installed, trusted pkg-config SDK. Never run the linked files."""
    result = {"machine_release": False, "driver_verified": False, "packages": {}}
    if not shutil.which("pkg-config") or not shutil.which("c++"):
        result["status"] = "missing build tools"
        return result
    for lib in ("aravis-0.8", "glib-2.0", "llt", "mescan"):
        version = subprocess.run(
            ["pkg-config", "--modversion", lib], capture_output=True, text=True, check=False
        )
        result["packages"][lib] = version.stdout.strip() if version.returncode == 0 else None
    with TemporaryDirectory() as tmp:
        for index, name in enumerate(("aravis", "conversion"), 1):
            deps = list(result["packages"])[: index * 2]
            if not all(result["packages"][k] for k in deps):
                result[name] = "dependencies missing"
                continue
            flags = shlex.split(
                subprocess.check_output(["pkg-config", "--cflags", "--libs", *deps], text=True)
            )
            args = [
                "c++",
                "-std=c++17",
                *(["-DCHECK_LLT"] if index == 2 else []),
                str(SOURCE),
                *flags,
                "-o",
                str(Path(tmp) / name),
            ]
            build = subprocess.run(args, check=False, capture_output=True, text=True, timeout=60)
            result[name] = "linked" if build.returncode == 0 else "failed"
            if build.returncode:
                result[name + "_error"] = build.stderr[-1400:]
    return result


def attachment(path):
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError("missing or empty attachment")
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def intake(folder, *, record=None):
    """Hash local records without copying their content into public results."""
    template = ROOT / "docs/results/vendor/request.json"
    required = json.loads(template.read_text())
    if record is None:
        record = json.loads((folder / "request.json").read_text())
    if not isinstance(record, dict) or set(record) != set(required):
        raise ValueError("incorrect record sections")
    report = {"machine_release": False, "purchase_authorized": False, "reviewed": False, "sections": {}}
    for section, fields in required.items():
        group = record[section]
        if not isinstance(group, dict) or set(group) != set(fields):
            raise ValueError("unexpected fields for " + section)
        missing = []
        hashes = {}
        for key, val in group.items():
            if val is None or val == "":
                missing.append(key)
                continue
            if type(val) != str or not val.strip():
                raise ValueError("expected text in " + key)
            if key.endswith("_file"):
                path = (folder / val).resolve()
                if not path.is_relative_to(folder.resolve()):
                    raise ValueError("attachment outside local folder")
                hashes[key] = attachment(path)
                if key == "gsdml_file":
                    report["fieldbus"] = inspect_gsd(path)
        report["sections"][section] = {
            "missing": missing,
            "files": hashes,
            "status": "incomplete" if missing else "unverified",
        }
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--gsdml", type=Path)
    mode.add_argument("--sdk", action="store_true")
    mode.add_argument("--folder", type=Path)
    args = p.parse_args()
    print(
        json.dumps(
            probe() if args.sdk else inspect_gsd(args.gsdml) if args.gsdml else intake(args.folder),
            indent=2,
        )
    )
