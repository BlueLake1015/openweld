"""Offline inspection of OW-CAP1 bench logs and signed quadrature scales."""

from dataclasses import asdict, dataclass
from math import isfinite, sqrt

from .gantry import Setup, validate_plan


@dataclass(frozen=True)
class AxisGauge:
    origin_mm: float
    mm_per_count: float
    minimum_count: int
    maximum_count: int
    fit_peak_mm: float
    check_peak_mm: float

    def position(self, count):
        if not self.minimum_count <= count <= self.maximum_count:
            raise ValueError("outside measured gauge span")
        return self.origin_mm + count * self.mm_per_count


def _finite(value):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("expected finite gauge value")
    return value


def fit_axis(origin_mm, fit, check):
    """Fit signed displacement per count, keeping the validation points out of the fit."""
    origin = _finite(origin_mm)
    if not isinstance(fit, list) or not isinstance(check, list) or len(fit) < 2 or len(check) < 2:
        raise ValueError("need at least two fit and two check readings")
    seen = set()
    for count, mm in fit + check:
        if type(count) is not int or count == 0 or abs(count) > 6000000 or count in seen:
            raise ValueError("expected distinct nonzero gauge counts")
        seen.add(count)
        _finite(mm)
    scale = sum(c * y for c, y in fit) / sum(c * c for c, _ in fit)
    lo = min([0] + [c for c, _ in fit])
    hi = max([0] + [c for c, _ in fit])
    if not isfinite(scale) or scale == 0 or (hi - lo) * abs(scale) < 1:
        raise ValueError("insufficient calibration span")
    if any(not lo <= c <= hi for c, _ in check):
        raise ValueError("check points outside fit span")

    def peak(values):
        return max(abs(mm - c * scale) for c, mm in values)

    result = AxisGauge(origin, scale, lo, hi, peak(fit), peak(check))
    if max(result.fit_peak_mm, result.check_peak_mm) > 0.025:
        raise ValueError("gauge residual exceeds 0.025 mm")
    return result


def read_log(stream):
    header = next(stream, "").strip().split(",")
    if header[:2] == ["OWCAP1", "FAULT"]:
        raise ValueError(f"capture invalidated by recorder ({','.join(header[2:])})")
    if len(header) != 3 or header[:2] != ["OWCAP1", "100000"]:
        raise ValueError("expected OWCAP1 100 kHz recording")
    count = int(header[2])
    if not 2 <= count <= 7600:
        raise ValueError("invalid row count")
    rows = []
    for i in range(count):
        fields = next(stream, "").strip().split(",")
        if len(fields) != 6:
            raise ValueError(f"truncated or malformed record {i}")
        seq, tick, x, y, trigger, loads = map(int, fields)
        if seq != i or not 0 <= tick < 6000000 or trigger not in (0, 1) or loads not in (0, 1, 2):
            raise ValueError(f"bad sequence, event or simultaneous loads at record {i}")
        if i == 0:
            if tick or x or y:
                raise ValueError("capture must start at zero counts and time")
        else:
            t0, x0, y0, _, previous_loads = rows[-1]
            if not t0 < tick <= (t0 // 1000 + 1) * 1000:
                raise ValueError("missing periodic record or time reversal")
            if max(abs(x - x0), abs(y - y0)) > tick - t0:
                raise ValueError("impossible quadrature count jump")
            if tick % 1000 and not trigger and loads == previous_loads and i < count - 1:
                raise ValueError("unexpected intermediate record")
        rows.append((tick, x, y, trigger, loads))
    if rows[-1][3] or next(stream, "").strip() != f"END,{count}" or any(line.strip() for line in stream):
        raise ValueError("missing end marker or extra data")
    return rows


def audit(stream, setup: Setup, gauge, reference=None):
    """Review a complete recording. Ordinals are not camera exposure identities."""
    if (
        setup.stations != 95
        or setup.spacing_mm != 1
        or setup.speed_mm_s != 3
        or setup.lead_mm not in (30, 60)
        or setup.x_start_mm != 143
        or setup.y_nominal_mm != 290
        or setup.z_mm != 100
    ):
        raise ValueError("expected fixed Arc One pilot setup")
    if not isinstance(gauge["fixture_id"], str) or not gauge["fixture_id"].strip():
        raise ValueError("missing fixture identity")
    gx = fit_axis(**gauge["x"])
    gy = fit_axis(**gauge["y"])
    if reference is not None:
        reference = validate_plan(setup, reference)
    rows = read_log(stream)
    triggers = [r for r in rows if r[3]]
    if len(triggers) != setup.stations:
        raise ValueError("wrong exposure count")
    first = triggers[0][0]
    start = setup.x_start_mm - setup.lead_mm
    finish = setup.x(setup.stations - 1)
    events = []
    errors = []
    clock_peak = 0.0
    previous = None
    transitions = 0
    for tick, x, y, trigger, loads in rows:
        t = (tick - first) / 100000
        px = gx.position(x)
        py = gy.position(y)
        if not 0 <= px <= 380 or not 285 <= py <= 295:
            raise ValueError("position outside pilot envelope")
        if previous is not None:
            if px < previous[0] - 1e-8:
                raise ValueError("reverse X travel")
            transitions += int(loads != previous[1])
        previous = px, loads
        if t < 0:
            continue
        clock_peak = max(clock_peak, abs(px - start - t * setup.speed_mm_s))
        if clock_peak > 0.05:
            raise ValueError("position disagrees with pilot travel clock")
        if trigger:
            i = len(events)
            if abs(t - i * setup.period) > 0.010 or abs(px + setup.lead_mm - setup.x(i)) > 0.00125:
                raise ValueError(f"trigger {i} is not registered at its station")
            events.append({"ordinal": i, "capture_s": t, "x_mm": px, "y_mm": py})
        if reference is not None and setup.x_start_mm <= px <= finish:
            idx = px - setup.x_start_mm
            j = min(int(idx), len(reference) - 2)
            predicted = reference[j] + (idx - j) * (reference[j + 1] - reference[j])
            errors.append(py - predicted)
    if abs(previous[0] - finish) > 0.005:
        raise ValueError("recording ended away from final target")
    result = {
        "observation_only": True,
        "fixture_id": gauge["fixture_id"],
        "samples": len(rows),
        "exposures": len(events),
        "load_transitions": transitions,
        "x_gauge": asdict(gx),
        "y_gauge": asdict(gy),
        "clock_peak_mm": clock_peak,
        "trigger_poses": events,
    }
    if reference is not None:
        if not errors:
            raise ValueError("no travel samples")
        result["path_comparison"] = {
            "samples": len(errors),
            "peak_mm": max(map(abs, errors)),
            "rms_mm": sqrt(sum(e * e for e in errors) / len(errors)),
        }
    return result
