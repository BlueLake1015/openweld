"""Integration with the isolated LinuxCNC external-offset planner."""

import json
import subprocess

import pytest

from tools.motion_review import ROOT, run


@pytest.fixture(scope="module")
def exe(tmp_path_factory):
    build = tmp_path_factory.mktemp("motion")
    subprocess.run(["make", "-C", str(ROOT / "motion"), "test", f"BUILD={build}"], check=True)
    return build / "replay"


def trace(lead):
    report = json.loads((ROOT / "docs/results/pilot/review.json").read_text())
    for r in report["targets"]:
        r["due_s"] -= (60 - lead) / 3
    return report


@pytest.mark.parametrize("lead", [30, 60])
def test_planner(exe, lead):
    result = run(trace(lead), exe)
    assert result["simulation_only"] and result["stations"] == 95
    assert result["peak_mm"] < 0.003
    assert 0.1 < result["peak_offset_speed_mm_s"] <= 2.00001
    assert 0 < result["peak_offset_accel_mm_s2"] <= 50.00001


@pytest.mark.parametrize("kind", ["speed", "missing", "clock", "nonfinite", "jump", "disagreement"])
def test_bad_stream(kind, exe):
    data = trace(60)
    p = data["targets"][40]
    if kind == "speed":
        p["due_s"] += 0.1
    elif kind == "missing":
        data["targets"].pop()
    elif kind == "clock":
        p["received_s"] += 0.3
    elif kind == "nonfinite":
        p["baseline_mm"] = float("nan")
    elif kind == "disagreement":
        p["y_mm"] += 0.1
    else:
        p["correction_mm"] -= 0.35
        p["y_mm"] -= 0.35
    with pytest.raises(ValueError):
        run(data, exe)


def test_native_soft_limit(exe):
    data = trace(30)
    text = "30\n" + "".join(f"{r['received_s']} 579.99 {r['correction_mm']}\n" for r in data["targets"])
    result = subprocess.run([exe], input=text, capture_output=True, check=False, text=True)
    assert result.returncode == 4 and "soft limit" in result.stderr


@pytest.mark.parametrize("lead", [30, 60])
def test_two_way_exposures(exe, lead):
    from dataclasses import replace

    from tools.feedback_trial import SETUP, prescan, trial

    baseline = prescan(replace(SETUP, lead_mm=lead))
    normal, rows = trial(lead, baseline, "normal", exe.with_name("feedback"))
    offline, _ = trial(lead, baseline, "open", exe.with_name("feedback"))
    assert normal["captures"] == offline["captures"] == 95
    assert normal["rms_seam_error_mm"] < 0.01 and offline["rms_seam_error_mm"] > 0.4
    # Feedback actually displaced the carriage during later exposures.
    assert normal["peak_encoder_displacement_from_nominal_path_mm"] > 0.5
    assert abs(normal["last_exposure_y_mm"] - offline["last_exposure_y_mm"]) > 0.5
    assert rows[-1][-1] == 95 and rows[-1][1] == 237
    assert max(abs(plant - enc) for _, _, _, _, plant, enc, _ in rows) <= 0.001251


@pytest.mark.parametrize(
    "mode", ["no-encoder", "stale", "x-stall", "y-stall", "profile-loss", "external-stop", "limit"]
)
def test_fault_request(exe, mode):
    from tools.feedback_trial import trial

    baseline = [r["baseline_mm"] for r in trace(30)["targets"]]
    result, _ = trial(30, baseline, mode, exe.with_name("feedback"))
    assert result["stop_request"] and 0 <= result["detection_ms"] <= 50
    assert result["acknowledged"] < 95
