"""Recorded OV9281-size monochrome frames to groove profiles. No device I/O."""

import json

import numpy as np

from .gantry import Frame


def stripe_profile(image, matrix):
    """Project an undistorted stripe into a calibrated laser plane, then sample it."""
    if image.shape != (800, 1280) or image.dtype != np.uint8:
        raise ValueError("expected an 800 x 1280 uint8 monochrome frame")
    h = np.asarray(matrix, dtype=float)
    if h.shape != (3, 3) or not np.isfinite(h).all() or np.linalg.matrix_rank(h) != 3:
        raise ValueError("invalid laser-plane homography")
    # Conservative bench gate. Reject a second reflection, dropout or clipping
    # rather than inventing a groove through an unresolved return.
    bright = image >= 100
    count = bright.sum(axis=0)
    if (
        (image == 255).any()
        or (bright[0] | bright[-1]).any()
        or not ((count >= 2) & (count <= 12)).all()
    ):
        raise ValueError("missing, clipped or broad stripe")
    starts = (bright[1:] & ~bright[:-1]).sum(axis=0)
    if (starts != 1).any():
        raise ValueError("ambiguous stripe")
    rows, cols = bright.nonzero()
    weights = image[rows, cols].astype(float) - 99
    v = np.bincount(cols, weights=weights * rows) / np.bincount(cols, weights=weights)
    uv = np.vstack((np.arange(1280), v, np.ones(1280)))
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        proj = h @ uv
        index, height = proj[:2] / proj[2]
    if (
        not np.isfinite(proj).all()
        or not ((proj[2] > 0).all() or (proj[2] < 0).all())
        or not np.isfinite(height).all()
    ):
        raise ValueError("invalid projection onto laser plane")
    step = np.diff(index)
    if not (
        np.isfinite(index).all()
        and (step > 0).all()
        and step.max() <= 4
        and index[0] <= 0
        and index[-1] >= 2047
    ):
        raise ValueError("incomplete or folded stripe projection")
    return np.interp(np.arange(2048), index, height).tolist()


def read_stripes(setup, metadata, stack):
    """One timestamp and carriage pose per recorded image in acquisition order."""
    if setup.sensor != "groove" or metadata is None or str(metadata) == "-":
        raise ValueError("stripe input requires groove mode and a metadata JSON file")
    data = json.loads(metadata.read_text())
    if not isinstance(data, dict) or set(data) != {"homography", "poses"}:
        raise ValueError("expected homography and poses")
    poses = data["poses"]
    if not isinstance(poses, list) or len(poses) != setup.stations:
        raise ValueError("pose count must match station count")
    images = np.load(stack, mmap_mode="r", allow_pickle=False)
    if not isinstance(images, np.memmap) or images.shape != (setup.stations, 800, 1280):
        raise ValueError("expected an N x 800 x 1280 .npy image stack")
    for i, (image, pose) in enumerate(zip(images, poses, strict=True)):
        try:
            yield Frame(profile=stripe_profile(image, data["homography"]), **pose)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"image {i}: {exc}") from exc
