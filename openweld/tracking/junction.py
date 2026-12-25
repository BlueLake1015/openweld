"""Diagnostic pixel-space joint location on two approximately straight stripe arms."""

# SPDX-License-Identifier: Apache-2.0
import base64
import hashlib
import io
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d


@dataclass(frozen=True)
class Junction:
    x: float
    y: float
    feature: str
    left: tuple
    right: tuple
    supported: int


def stripe(image):
    a = np.asarray(image, dtype=np.float32)
    if a.ndim != 2 or min(a.shape) < 128 or not np.isfinite(a).all() or a.min() < 0 or a.max() > 255:
        raise ValueError("invalid greyscale image")
    # Integrate over the stripe width. Subtract a wider neighborhood to
    # suppress gradients, then refine only inside the chosen band.
    local = uniform_filter1d(a, 5, axis=1)
    response = uniform_filter1d(local, 11, axis=0) - uniform_filter1d(local, 61, axis=0)
    x = np.arange(a.shape[1])
    y = response.argmax(axis=0)
    level = response[y, x]
    rows = np.clip(y[None, :] + np.arange(-12, 13)[:, None], 0, len(a) - 1)
    mass = np.maximum(response[rows, x], 0)
    center = (mass * rows).sum(axis=0) / np.maximum(0.001, mass.sum(axis=0))
    good = (level >= 8) & (y > 5) & (y < len(a) - 6)
    return np.where(good, center, np.nan), response


def models(values):
    # Deterministic two-point consensus. A line may describe a partial arm.
    valid = np.flatnonzero(np.isfinite(values))
    if len(valid) < 90:
        return None
    cols = valid[np.linspace(0, len(valid) - 1, 45).astype(int)]
    a, b = np.triu_indices(len(cols), 1)
    use = cols[b] - cols[a] > 45
    a, b = cols[a[use]], cols[b[use]]
    m = (values[b] - values[a]) / (b - a)
    c = values[a] - m * a
    x = np.arange(0, len(values), 4)
    e = np.abs(x * m[:, None] + c[:, None] - values[x])
    support = np.where(e < 9, 1 - (e / 9) ** 2, 0)
    # Evaluate possible breakpoints using cumulative support on each side.
    prefix = np.cumsum(support, axis=1)
    suffix = prefix[:, -1:] - prefix
    score = prefix.max(axis=0) + suffix.max(axis=0)
    score[(prefix.max(axis=0) < 15) | (suffix.max(axis=0) < 15)] = 0
    k = int(score.argmax())
    if not score[k]:
        return None
    left, right = prefix[:, k].argmax(), suffix[:, k].argmax()
    return int(x[k]), (m[left], c[left]), (m[right], c[right])


def fit(values, mask, model):
    x = np.arange(len(values))
    m, c = model
    for limit in (11, 7, 5):
        used = mask & (abs(values - (m * x + c)) < limit)
        if used.sum() < 45 or np.ptp(x[used]) < 50:
            return None
        m, c = np.polyfit(x[used], values[used], 1)
    return float(m), float(c)


def locate(values, response):
    pair = models(values)
    if not pair:
        return None
    cut, left, right = pair
    x = np.arange(len(values))
    left = fit(values, x <= cut, left)
    right = fit(values, x > cut, right)
    if left is None or right is None:
        return None
    a, b = left
    c, d = right
    yl, yr = x * a + b, x * c + d
    on_left = abs(values - yl) < 7
    on_right = abs(values - yr) < 7
    if max(abs(a), abs(c)) > 2.0:
        return None
    if 0.08 < abs(a - c) < 0.8 and abs(yl[cut] - yr[cut]) < 13:
        # Locate a bend by its departure from the mean arm direction.
        # Long lines alone can place their intersection far from the corner.
        mid = (yl + yr) / 2
        cross = (d - b) / (a - c)
        near = (abs(x - cross) < 65) & (np.minimum(abs(values - yl), abs(values - yr)) < 9)
        signed = (values - mid) * np.sign(a - c)
        # Repeated support on either side keeps a single bright outlier from winning.
        count = np.convolve(near.astype(int), np.ones(11), "same")
        score = np.convolve(np.where(near, signed, 0), np.ones(11), "same") / np.maximum(count, 1)
        if count.max() < 7:
            return None
        apex = np.argmax(np.where(count >= 7, score, -np.inf))
        center = apex
        vertical = mid[apex] + score[apex] * np.sign(a - c)
        kind = "bend"
    elif abs(yl[cut] - yr[cut]) > 9:
        i = np.flatnonzero(on_left & (x <= cut))[-1]
        j = np.flatnonzero(on_right & (x > cut))[0]
        if j - i > 105 or abs(yl[i] - yr[j]) > 130 or abs(yl[i] - yr[j]) < 6:
            return None
        center = (i + j) * 0.5
        vertical = (yl[i] + yr[j]) * 0.5
        kind = "step"
    elif abs(a - c) <= 0.08:
        # Dark interval in the collinear band. Do not select among
        # several equally plausible interruptions.
        # Contrast against the weaker of two local shoulders.
        band = np.rint((yl + yr) / 2).astype(int)
        level = np.maximum(
            response[np.clip(band[None, :] + np.arange(-6, 7)[:, None], 0, len(response) - 1), x].max(
                axis=0
            ),
            0,
        )
        smooth = uniform_filter1d(level, 5)
        shoulder = uniform_filter1d(level, 26)
        normal = np.minimum(np.roll(shoulder, 28), np.roll(shoulder, -28))
        gap = 1 - smooth / np.maximum(normal, 1)
        gap[(x < 0.18 * len(x)) | (x > 0.82 * len(x)) | (normal < 40)] = 0
        j = int(np.argmax(gap))
        if gap[j] < 0.40 or np.max(gap[abs(x - j) > 55]) > 0.9 * gap[j]:
            return None
        bounds = np.flatnonzero(gap < 0.3 * gap[j])
        lo = bounds[bounds < j][-1]
        hi = bounds[bounds > j][0]
        center = (lo + hi) * 0.5
        vertical = ((a + c) * center + b + d) / 2
        kind = "break"
    else:
        return None
    good = np.where(x < center, on_left, on_right)
    if not 0.18 * len(x) < center < 0.82 * len(x):
        return None
    if (
        good.sum() < 0.45 * len(values)
        or min(
            good[(x >= center - 130) & (x < center)].sum(),
            good[(x > center) & (x <= center + 130)].sum(),
        )
        < 45
    ):
        return None
    return Junction(float(center), float(vertical), kind, left, right, int(good.sum()))


def detect(image):
    values, response = stripe(image)
    return locate(values, response)


def compare(reference, follow):
    """Check corresponding features at a single matched station. Return a pixel displacement."""
    if reference is None or follow is None:
        return None
    if reference.feature != follow.feature:
        return None
    dx = follow.x - reference.x
    dy = follow.y - reference.y
    if not np.hypot(dx, dy) <= 25:
        return None
    for (m, b), (n, d) in ((reference.left, follow.left), (reference.right, follow.right)):
        if not abs(m - n) <= 0.04 or not abs(m * reference.x + b + dy - (n * follow.x + d)) <= 5:
            return None
    return float(dx), float(dy)


def stack(path):
    a = np.load(path, mmap_mode="r", allow_pickle=False)
    if (
        not isinstance(a, np.memmap)
        or a.ndim != 3
        or a.dtype != np.uint8
        or not len(a)
        or min(a.shape[1:]) < 128
    ):
        if isinstance(a, np.lib.npyio.NpzFile):
            a.close()
        raise ValueError("expected nonempty N x height x width uint8 .npy")
    return a


def digest(frame):
    return hashlib.sha256(frame.tobytes()).hexdigest()


def reviewer(path):
    """Inline only the images for a blind reference review. No detector overlays."""
    from PIL import Image

    a = stack(path)
    frames = []
    for frame in a:
        with io.BytesIO() as buf:
            Image.fromarray(frame).save(buf, format="PNG")
            frames.append({"sha256": digest(frame), "png": base64.b64encode(buf.getvalue()).decode()})
    return (
        Path(__file__)
        .with_name("junction.html")
        .read_text()
        .replace("__FRAMES__", json.dumps(frames))
        .replace("__SHAPE__", json.dumps(a.shape))
    )


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate review field")
        result[k] = v
    return result


def read_marks(path, a):
    data = json.loads(path.read_text(), object_pairs_hook=unique)
    if (
        not isinstance(data, dict)
        or set(data) != {"schema", "shape", "frames"}
        or data["schema"] != "openweld.junction.marks.v1"
        or data["shape"] != list(a.shape)
        or not isinstance(data["frames"], list)
        or len(data["frames"]) != len(a)
    ):
        raise ValueError("invalid review or shape")
    points = []
    for i, (r, frame) in enumerate(zip(data["frames"], a, strict=True)):
        if (
            not isinstance(r, dict)
            or set(r) != {"index", "sha256", "point"}
            or type(r["index"]) != int
            or r["index"] != i
            or r["sha256"] != digest(frame)
        ):
            raise ValueError("reference mismatch")
        point = r["point"]
        if point is not None and (
            not isinstance(point, list)
            or len(point) != 2
            or not all(
                type(v) in (float, int) and 0 <= v < s
                for v, s in zip(point, frame.shape[::-1], strict=True)
            )
        ):
            raise ValueError("invalid mark")
        points.append(point)
    return points


def recorded(scan, follow=None, marks=None):
    """Aligned stacks in pixel units. Index correspondence is a caller assumption."""
    a = stack(scan)
    b = stack(follow) if follow else None
    if b is not None and a.shape != b.shape:
        raise ValueError("frame count or resolution changed")
    points = read_marks(marks, a) if marks else None
    records = []
    for i, frame in enumerate(a):
        base = detect(frame)
        row = {"index": i, "sha256": digest(frame), "reference": asdict(base) if base else None}
        status = "unreviewed"
        if points is not None:
            point = points[i]
            status = "withheld"
            if point and base:
                dist = float(np.hypot(base.x - point[0], base.y - point[1]))
                row["mark_distance_px"] = dist
                status = "consistent" if dist <= 10 else "disagreement"
        row["reference_review"] = status
        if b is not None:
            current = detect(b[i])
            change = compare(base, current)
            row.update(
                follow=asdict(current) if current else None,
                follow_sha256=digest(b[i]),
                candidate_delta_px=change,
                reviewed_delta_px=change if status == "consistent" else None,
            )
        records.append(row)
    return {
        "schema": "openweld.junction.pixels.v1",
        "machine_release": False,
        "observation_only": True,
        "shape": list(a.shape),
        "records": records,
    }
