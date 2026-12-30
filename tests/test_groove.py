"""Groove detection on synthetic profiles with known geometry."""

# SPDX-License-Identifier: Apache-2.0
import numpy as np
import pytest

from openweld.process.wps import Groove
from openweld.sim.cell import Plate
from openweld.tracking.groove import NoGroove, detect

JOINT = Groove()
Y = np.linspace(-12, 12, 400)


def profile(centre=0.0, height=0.0, noise=0.03, seed=0, joint=JOINT, **plate):
    rng = np.random.default_rng(seed)
    z = Plate(joint, 0, 100, centre, height, **plate).surface(50, Y)
    return z + rng.normal(0, noise, Y.size)


@pytest.mark.parametrize("joint", [JOINT, Groove(gap_mm=0), Groove(8, 50, 2, 1), Groove(5, 80, 1, 1)])
def test_position(joint):
    errors = []
    for seed in range(40):
        rng = np.random.default_rng(seed + 500)
        c, h, tilt = rng.uniform(-3, 3), rng.uniform(-2, 2), rng.uniform(-0.05, 0.05)
        fit = detect(Y, profile(c, h, seed=seed, joint=joint, tilt=tilt), joint)
        errors.append([fit.y_mm - c, fit.z_mm - h])
    assert np.abs(errors).max() < 0.08


def test_noise_and_missing_points():
    found = 0
    for seed in range(100):
        rng = np.random.default_rng(seed)
        z = profile(1.0, seed=seed)
        spikes = rng.random(Y.size) < 0.05
        z[spikes] += rng.uniform(0.5, 6, spikes.sum())
        z[rng.random(Y.size) < 0.15] = np.nan
        try:
            fit = detect(Y, z, JOINT)
        except NoGroove:
            continue
        found += 1
        assert abs(fit.y_mm - 1) < 0.15 and abs(fit.z_mm) < 0.1
    assert found >= 95


def scratch():
    z = np.random.default_rng(1).normal(0, 0.03, Y.size)
    z[195:203] -= 0.3
    return z


def two():
    return np.minimum(profile(-6), profile(6))


def step():
    return np.where(Y < 0, 0.0, -5.0)


def ramp():  # one groove wall and no second one
    return -np.clip((Y + 3) * 1.7, 0, 5)


@pytest.mark.parametrize(
    "z",
    [
        np.zeros(Y.size),
        scratch(),
        two(),
        step(),
        ramp(),
        profile(tacks=[(40, 60)]),
        profile(joint=Groove(6, 90, 2, 1)),
        profile(joint=Groove(6, 60, 5, 1)),
        profile(centre=9.5),
        np.where(Y > -2, np.nan, profile()),
        np.full(Y.size, np.nan),
        np.random.default_rng(2).normal(0, 3, Y.size),
    ],
    ids="flat scratch two step ramp tack wide-angle wide-gap edge half empty noise".split(),
)
def test_wrong_shapes_are_refused(z):
    with pytest.raises(NoGroove):
        detect(Y, z, JOINT)


def test_layout():
    with pytest.raises(NoGroove):
        detect(Y, np.zeros(5), JOINT)
