from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.signal import savgol_filter
from scipy.stats import zscore
from sklearn.linear_model import LinearRegression, RANSACRegressor

Z_THRESHOLD = 2.2
JUMP_THRESHOLD = 3.0
SMOOTH_WINDOW = 51
GRADIENT_THRESHOLD = 0.2
RANSAC_THRESHOLD = 0.5
RANSAC_TRIALS = 100


def load_profiles(path, flip=True):
    # 0 means no return. The sign is flipped so the groove points down.
    y = pd.read_csv(path).to_numpy(dtype=float)
    y[y == 0] = np.nan
    return -y if flip else y


def interpolate_nan(y):
    y = y.copy()
    bad = np.isnan(y)
    if bad.any() and not bad.all():
        idx = np.arange(len(y))
        y[bad] = np.interp(idx[bad], idx[~bad], y[~bad])
    return y


def clean_profile(y, z_threshold=Z_THRESHOLD, jump=JUMP_THRESHOLD):
    y = y.copy()
    valid = ~np.isnan(y)
    if valid.sum() > 2:
        z = zscore(y, nan_policy="omit")
        y[np.abs(z) > z_threshold] = np.nan
    step = np.abs(np.diff(y, prepend=y[0]))
    y[step > jump] = np.nan
    return interpolate_nan(y)


def find_edges(clean):
    # Edges are the first points from each end where the smoothed gradient passes +-0.2.
    window = min(SMOOTH_WINDOW, len(clean) // 2 * 2 - 1)
    g = np.gradient(savgol_filter(clean, window, 2))
    half = len(g) // 2
    falling = g[:half] < -GRADIENT_THRESHOLD
    rising = g[::-1][:half] > GRADIENT_THRESHOLD
    if not falling.any() or not rising.any():
        return None
    return int(np.argmax(falling)), len(g) - 1 - int(np.argmax(rising))


@dataclass
class Walls:
    left: tuple  # slope, intercept
    right: tuple
    left_inliers: np.ndarray
    right_inliers: np.ndarray
    x_left: np.ndarray
    x_right: np.ndarray


def _ransac(x, y, seed):
    model = RANSACRegressor(
        LinearRegression(),
        residual_threshold=RANSAC_THRESHOLD,
        max_trials=RANSAC_TRIALS,
        random_state=seed,
    )
    model.fit(x.reshape(-1, 1), y)
    return (model.estimator_.coef_[0], model.estimator_.intercept_), model.inlier_mask_


def _intersect(a, b):
    return (b[1] - a[1]) / (a[0] - b[0]) if a[0] != b[0] else np.nan


def fit_walls(clean, left, right, seed=0):
    # Each wall is fitted over the half of the groove width next to its edge.
    reach = (right - left) // 2
    x = np.arange(len(clean))
    xl, xr = x[left : left + reach], x[right - reach : right]
    yl, yr = clean[xl], clean[xr]
    line_l, in_l = _ransac(xl.astype(float), yl, seed)
    line_r, in_r = _ransac(xr.astype(float), yr, seed)
    ols_l, ols_r = np.polyfit(xl, yl, 1), np.polyfit(xr, yr, 1)
    root = _intersect(line_l, line_r)
    ols_root = _intersect(ols_l, ols_r)
    return {
        "root": root,
        "root_y": line_l[0] * root + line_l[1],
        "ols_root": ols_root,
        "ols_root_y": ols_l[0] * ols_root + ols_l[1],
        "ols": (tuple(ols_l), tuple(ols_r)),
        "walls": Walls(line_l, line_r, in_l, in_r, xl, xr),
    }


def analyse_profile(raw, seed=0):
    clean = clean_profile(raw)
    edges = find_edges(clean)
    if edges is None:
        return {"clean": clean, "ok": False}
    out = fit_walls(clean, *edges, seed=seed)
    inl = np.r_[out["walls"].left_inliers, out["walls"].right_inliers].mean()
    return {
        "clean": clean,
        "ok": True,
        "left": edges[0],
        "right": edges[1],
        "inlier_fraction": float(inl),
        **out,
    }


def analyse_scans(profiles, seed=0):
    rows = []
    for raw in profiles:
        r = analyse_profile(raw, seed)
        if r["ok"]:
            rows.append(
                {
                    "left": r["left"],
                    "root": r["root"],
                    "root_ols": r["ols_root"],
                    "right": r["right"],
                    "inlier_fraction": r["inlier_fraction"],
                }
            )
        else:
            rows.append(
                {
                    "left": np.nan,
                    "root": np.nan,
                    "root_ols": np.nan,
                    "right": np.nan,
                    "inlier_fraction": np.nan,
                }
            )
    return pd.DataFrame(rows)
