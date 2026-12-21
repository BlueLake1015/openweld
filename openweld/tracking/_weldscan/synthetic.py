import numpy as np

LENGTH = 2048


def make_profile(rng, severity=1, length=LENGTH, geometry=None):
    # A V-groove between two tilted plates, in the sensor's raw units, with the failure modes of
    # the real scans: clusters of specular returns off the surface, short dropouts, a dead tail.
    # severity 0 has no reflections, 1 moderate, 2 heavy.
    # Returns the profile (dropouts are NaN) and the true left edge, root and right edge.
    g = geometry or {}
    left = g.get("left", rng.uniform(450, 1000))
    width = g.get("width", rng.uniform(700, 1000))
    right = left + width
    root = g.get("root", left + width * rng.uniform(0.38, 0.62))
    depth = g.get("depth", rng.uniform(100, 180))
    top = rng.uniform(-540, -460)
    tilt = rng.uniform(-0.04, 0.04)
    x = np.arange(length, dtype=float)
    plate = top + tilt * x
    y = plate.copy()
    wall_l = (x >= left) & (x <= root)
    wall_r = (x > root) & (x <= right)
    y[wall_l] = plate[wall_l] - depth * (x[wall_l] - left) / (root - left)
    y[wall_r] = plate[wall_r] - depth * (right - x[wall_r]) / (right - root)
    y[x > right] = plate[x > right]
    y += rng.normal(0, rng.uniform(0.2, 0.8), length)

    if severity:
        wave = np.convolve(rng.normal(0, 1, length), np.ones(150) / 150, mode="same")
        y += wave * rng.uniform(0, 12)
        many, reach = (4, 70) if severity == 1 else (9, 160)
        for _ in range(rng.integers(0, many)):
            centre = rng.uniform(root - 120, right - 60)
            half = rng.uniform(10, reach)
            span = (x > centre - half) & (x < centre + half)
            keep = span & (rng.random(length) < rng.uniform(0.3, 1.0))
            sign = rng.choice([-1, 1], p=[0.6, 0.4])
            arc = np.cumsum(rng.normal(0, 3, length))
            y[keep] += sign * (rng.uniform(15, 120) + np.abs(arc[keep] - arc[keep].mean()))
        if rng.random() < 0.5:
            c = rng.uniform(root - 60, root + 250)
            span = (x > c - 30) & (x < c + 30)
            y[span & (rng.random(length) < 0.5)] -= rng.uniform(150, 260)
        for i in rng.integers(0, length, rng.integers(0, 20)):
            y[i] += rng.choice([-1, 1]) * rng.uniform(20, 150)

    dead = np.zeros(length, bool)
    for _ in range(rng.integers(3, 15)):
        start = rng.integers(0, length)
        dead[start : start + rng.integers(1, 40)] = True
    dead[int(rng.uniform(1850, length)) :] |= rng.random() < 0.7
    y[dead] = np.nan
    return y, np.array([left, root, right])


def make_dataset(n, seed, severity=1):
    rng = np.random.default_rng(seed)
    ys, labels = zip(*(make_profile(rng, severity) for _ in range(n)), strict=True)
    return np.stack(ys), np.stack(labels)
