"""Private Batch 23 intake. Reviews files locally without opening devices or making orders."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import csv
import json
import re
from datetime import date
from pathlib import Path

from defusedxml import ElementTree as ET

from tools.drive_study import resolve
from tools.field_trial import OUT, limits
from tools.pilot_cabinet import read, write
from tools.release64 import quotes
from tools.release_review import estimate
from tools.vendor_inputs import NS, attachment, intake

BASE = OUT.parent / "vendor"
CPUS = ("6ES7214-1AG40-0XB0", "6ES7214-1AH50-0XB0")
STATES = ["sample", "input_hex", "voltage_hundredths", "current_tenths"]
LEADS = ["axis", "plus_10_rev_mm", "minus_10_rev_mm", "return_mm"]
EXTRA = {
    "142_optics": (
        "scanner_step_file",
        "scanner_drawing_file",
        "evaluated_rows",
        "profile_points",
        "repeat_ms",
    ),
    "145_mapping": ("module_id", "io_block_id", "input_bytes", "output_bytes", "byte_order"),
    "146_controller": ("cpu_order_id", "cpu_firmware", "tia_version", "project_archive_file"),
    "150_procurement": ("quotation_evidence_file", "stock_reconciliation_file"),
}
# Each original field belongs to exactly one receiving discipline.
GROUPS = {
    142: ("65_geometry", ("scanner_variant",)),
    143: ("66_scanner", None),
    144: ("65_geometry", None),
    145: ("67_fieldbus", None),
    146: ("67_fieldbus", ("controller_export_file",)),
    147: ("68_motion", None),
    148: ("69_facility", None),
    149: ("70_independent_review", None),
    150: (None, ()),
}


def template():
    values = json.loads((BASE / "request.json").read_text())
    values.update({group: dict.fromkeys(names) for group, names in EXTRA.items()})
    return values


def initialize(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    (folder / "request.json").write_text(json.dumps(template(), indent=2) + "\n")
    for src in (BASE / "independent.csv", OUT.parent / "review/quotes.csv"):
        (folder / src.name).write_bytes(src.read_bytes())
    for name, fields in [("states", STATES), ("lead", LEADS)]:
        write(folder / (name + ".csv"), fields, [])


def local(folder, name):
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError("record outside private folder")
    return path


def unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def rows(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != fields:
            raise ValueError("unexpected columns in " + path.name)
        data = list(reader)
    if any(None in r or None in r.values() for r in data):
        raise ValueError("ragged CSV")
    return data


def words(samples, order):
    """Compare already recorded PLC input bytes with independently supplied raw word values."""
    if order not in ("big", "little"):
        raise ValueError("expected big or little")
    possible = {"big", "little"}
    seen = set()
    pairs = set()
    for r in samples:
        key = r["sample"].strip()
        if not key or key in seen or not re.fullmatch("[a-fA-F0-9]{80}", r["input_hex"]):
            raise ValueError("missing or duplicate sample or wrong input length")
        seen.add(key)
        image = bytes.fromhex(r["input_hex"])
        expected = tuple(int(r[k]) for k in STATES[2:])
        if not all(0 <= n <= 32767 for n in expected):
            raise ValueError("reference word outside study range")
        pairs.add(expected)
        possible = {
            o
            for o in possible
            if tuple(int.from_bytes(image[i : i + 2], o) for i in (8, 10)) == expected
        }
    if len(pairs) < 2 or possible != {order}:
        raise ValueError("insufficient, ambiguous or contradictory known states")
    return len(seen)


def one(elements, identifier, kind):
    hits = [e for e in elements if e.get("ID") == identifier]
    if len(hits) != 1:
        raise ValueError("missing or ambiguous " + kind)
    return hits[0]


def mapping(path, summary, field, spec):
    """Conservative subset of GSDML. Unsupported module layouts need manual review."""
    if field["module_order_id"] != "4.044.016":
        raise ValueError("copper study order mismatch")
    if spec["input_bytes"] != "40" or spec["output_bytes"] != "40":
        raise ValueError("expected 40 bytes per direction")
    xml = ET.fromstring(path.read_bytes(), forbid_dtd=True)
    dap = one(xml.iter(NS + "DeviceAccessPointItem"), field["access_point"], "access point")
    mod = one(xml.iter(NS + "ModuleItem"), spec["module_id"], "module")
    refs = dap.findall(f"./{NS}UseableModules/{NS}ModuleItemRef")
    if not any(r.get("ModuleItemTarget") == spec["module_id"] for r in refs):
        raise ValueError("module outside selected access point")
    virtual = mod.findall(f"./{NS}VirtualSubmoduleList/{NS}VirtualSubmoduleItem")
    one(virtual, spec["io_block_id"], "virtual submodule")
    blocks = [b for b in summary["blocks"] if b["id"] == spec["io_block_id"]]
    if len(virtual) != 1 or len(blocks) != 1 or not blocks[0]["same_block_40_each"]:
        raise ValueError("unsupported or conflicting process image")
    if mod.find(NS + "UseableSubmodules") is not None:
        raise ValueError("additional slot selection requires review")


def project_cpu(path, expected):
    if expected not in CPUS:
        raise ValueError("CPU outside study")
    if path.stat().st_size > 32_000_000:
        raise ValueError("use a single controller XML export")
    root = ET.fromstring(path.read_bytes(), forbid_dtd=True)
    values = [v for node in root.iter() for v in (node.text or "", *node.attrib.values())]
    ids = {
        v.strip() for v in values if re.fullmatch(r"6ES72[0-9]{2}-[A-Z0-9]{5}-[A-Z0-9]{4}", v.strip())
    }
    if ids != {expected}:
        raise ValueError("controller order number missing or conflicting")
    return "CPU identifier only"


def assess(folder, as_of):
    raw = json.loads(local(folder, "request.json").read_text(), object_pairs_hook=unique)
    expected = template()
    if not isinstance(raw, dict) or set(raw) != set(expected):
        raise ValueError("unexpected request sections")
    files = {}
    for group, keys in expected.items():
        fields = raw[group]
        if not isinstance(fields, dict) or set(fields) != set(keys):
            raise ValueError("incorrect fields for " + group)
        for k, v in fields.items():
            if v is None or v == "":
                continue
            if type(v) != str or not v.strip() or v != v.strip():
                raise ValueError("expected trimmed text for " + k)
            if k.endswith("_file"):
                files[k] = attachment(local(folder, v))
    legacy = {k: v for k, v in raw.items() if k not in EXTRA}
    original = intake(folder, record=legacy)
    flat = {k: v for fields in raw.values() for k, v in fields.items()}
    checks = {}
    for phase, (section, keys) in GROUPS.items():
        if keys is None:
            keys = [k for k in raw[section] if k not in ("scanner_variant", "controller_export_file")]
        extra = [k for section in EXTRA if section.startswith(str(phase)) for k in EXTRA[section]]
        missing = [k for k in [*keys, *extra] if not flat[k]]
        checks[phase] = {
            "missing": missing,
            "evidence": "incomplete" if missing else "supplied but unverified",
            "release": "HOLD",
        }
    if flat["scanner_variant"] and flat["scanner_variant"] != "LLT3000-25/BL":
        raise ValueError("scanner variant outside study")
    if any(
        "4403508686" in re.sub("[,. ]", "", flat[k] or "")
        for k in ("torch_order_id", "coupling_order_id")
    ):
        raise ValueError("excluded straight torch clamping option")
    if flat["module_order_id"] and flat["module_order_id"] != "4.044.016":
        raise ValueError("copper study order mismatch")
    if flat["cpu_order_id"] and flat["cpu_order_id"] not in CPUS:
        raise ValueError("CPU outside study")
    if flat["byte_order"] and flat["byte_order"] not in ("big", "little"):
        raise ValueError("unsupported word order")
    if any(flat[k] and flat[k] != "40" for k in ("input_bytes", "output_bytes")):
        raise ValueError("expected 40 bytes per direction")
    if flat["repeat_ms"] and flat["repeat_ms"] not in ("2", "4"):
        raise ValueError("unsupported cadence")
    if flat["evaluated_rows"] and flat["evaluated_rows"] not in {str(r[0]) for r in limits()}:
        raise ValueError("unsupported matrix height")
    if (
        flat["image_and_word_order"]
        and flat["byte_order"]
        and flat["image_and_word_order"] != "standard-40-" + flat["byte_order"]
    ):
        raise ValueError("inconsistent image description")
    if flat["profile_points"] and flat["profile_points"] != "2048":
        raise ValueError("different point layout")
    if flat["evaluated_rows"] and flat["repeat_ms"]:
        row = next(
            (
                r
                for r in limits()
                if str(r[0]) == flat["evaluated_rows"] and str(r[4]) == flat["repeat_ms"]
            ),
            None,
        )
        if row is None or not row[-1]:
            raise ValueError("unreviewed or excessive scan rate")
        checks[142]["row_margin_us"] = row[6]
    field = raw["67_fieldbus"]
    spec = raw["145_mapping"]
    if (
        flat["gsdml_file"]
        and flat["access_point"]
        and sum(d["id"] == flat["access_point"] for d in original["fieldbus"]["access_points"]) != 1
    ):
        raise ValueError("access point not uniquely identified")
    if all(spec.values()) and all(field[k] for k in ("module_order_id", "access_point", "gsdml_file")):
        mapping(local(folder, flat["gsdml_file"]), original["fieldbus"], field, spec)
        checks[145]["block"] = "one declared 40/40 virtual submodule"
    if flat["known_states_file"] and spec["byte_order"]:
        checks[145]["matched_states"] = words(
            rows(local(folder, flat["known_states_file"]), STATES), spec["byte_order"]
        )
    if flat["controller_export_file"] and flat["cpu_order_id"]:
        checks[146]["project"] = project_cpu(
            local(folder, flat["controller_export_file"]), flat["cpu_order_id"]
        )
    if flat["lead_survey_file"]:
        checks[147]["leads"] = resolve(rows(local(folder, flat["lead_survey_file"]), LEADS))[
            "nominal_mm_per_turn"
        ]
    review = read(BASE / "independent.csv")
    supplied = rows(local(folder, "independent.csv"), list(review[0]))
    if len(supplied) != len(review) or any(
        any(a[k] != b[k] for k in list(a)[:5]) for a, b in zip(review, supplied, strict=True)
    ):
        raise ValueError("changed independent review scope")
    pending = []
    for r in supplied:
        if (
            any(not r[k].strip() for k in ("reviewer", "record_reference", "date", "disposition"))
            or r["disposition"] == "UNREVIEWED"
        ):
            pending.append(r["id"])
        else:
            if date.fromisoformat(r["date"]) > as_of:
                raise ValueError("review dated in future")
            files[r["id"]] = attachment(local(folder, r["record_reference"]))
    checks[149]["unsigned_or_incomplete"] = pending
    if pending:
        checks[149]["evidence"] = "incomplete"
    baseline = quotes()
    result = estimate(rows(local(folder, "quotes.csv"), list(baseline[0])), as_of, baseline)
    checks[150]["missing_quotes"] = len(result["missing"])
    checks[150]["expired_quotes"] = len(result["expired"])
    if result["missing"] or result["expired"]:
        checks[150]["evidence"] = "incomplete"
    for name in ("request.json", "independent.csv", "quotes.csv"):
        files[name] = attachment(local(folder, name))
    return {
        "machine_release": False,
        "purchase_authorized": False,
        "independent_review_verified": False,
        "phases": checks,
        "attachment_sha256": files,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--init", type=Path)
    mode.add_argument("--folder", type=Path)
    p.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    args = p.parse_args()
    if args.init:
        initialize(args.init)
    else:
        print(json.dumps(assess(args.folder, args.as_of), indent=2))
