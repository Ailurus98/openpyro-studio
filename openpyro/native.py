"""Optional native solver. Only load the binary bundled beside this module."""

import ctypes
import os
from pathlib import Path
import sys

import numpy as np


def _load():
    if os.environ.get("OPENPYRO_TRANSPORT") == "numpy":
        return None
    name = {
        "win32": "openpyro_transport.dll",
        "linux": "libopenpyro_transport.so",
        "darwin": "libopenpyro_transport.dylib",
    }.get(sys.platform)
    if not name:
        return None
    try:
        return ctypes.CDLL(str(Path(__file__).resolve().with_name(name)))
    except OSError:
        return None


_library = _load()


def _bind(name, *args):
    func = getattr(_library, name, None)
    if func is not None:
        func.argtypes = list(args)
        func.restype = ctypes.c_int
    return func


def _array(shape=None, *, ndim=None, output=False):
    flags = "C_CONTIGUOUS, ALIGNED" + (", WRITEABLE" if output else "")
    return np.ctypeslib.ndpointer(np.float64, shape=shape, ndim=ndim, flags=flags)


solver = _bind(
    "openpyro_solve_v1", ctypes.c_size_t, ctypes.c_size_t, _array(ndim=2),
    _array((16,)), _array((12, 8)), _array(ndim=3, output=True),
)
grains = _bind(
    "openpyro_grains_v1", ctypes.c_size_t, _array(ndim=2), _array((16,)),
    _array((12, 8)), _array((5,)), _array(ndim=3, output=True),
)
burn = _bind(
    "openpyro_burn_v1", _array((9,)), _array((65,)), _array((65,)),
    _array((65,), output=True), _array((65,), output=True),
)


def _parameters(center, size, seconds, epoch, wind, turbulence, scale, cfg, extra):
    theta = np.deg2rad(cfg["direction"])
    return np.array([
        *center, size, seconds, epoch, wind, turbulence, cfg["gust"], cfg["shear"],
        np.cos(theta), np.sin(theta), scale, *extra,
    ], dtype=np.float64)


def fly(origin, velocity, drag, release, duration, cue, seconds, epoch,
        wind, turbulence, scale, cfg, modes, masses):
    n = len(origin)
    rows = np.empty((n, 9))
    rows[:, :3] = origin
    rows[:, 3:6] = velocity
    rows[:, 6] = drag
    rows[:, 7] = release
    rows[:, 8] = duration
    params = _parameters(
        [cue[k] for k in "xyz"], cue["size"], seconds, epoch, wind, turbulence,
        scale, cfg, (cue["gravity"], 0, 0),
    )
    points = np.empty((n, 6, 3))
    status = grains(n, rows, params, modes, masses, points)
    if status:
        raise RuntimeError(f"OpenPyro grain solver returned status {status}")
    return points


def radiance(fluct, rng, sputter, life, power, variation, stutter,
             fade, decay, onset, seconds, ignition):
    # Consume only the original seeded pulse draws, in sample order.
    pulses = np.full(65, -1.0)
    if sputter:
        for i in range(65):
            if 0.64 < (i / 64) / life < 1:
                pulses[i] = rng.random()
    params = np.array([life, power, variation, stutter, fade, decay, onset,
                       seconds, ignition], dtype=np.float64)
    energy, heat = np.empty((2, 65))
    status = burn(params, fluct, pulses, energy, heat)
    if status:
        raise RuntimeError(f"OpenPyro burn solver returned status {status}")
    return energy.tolist(), heat.tolist()


def integrate(points, steps, pos, velocity, resistance, gravity, life, delay,
              split, impulse, center, size, seconds, epoch, wind, turbulence,
              scale, carrier, cfg, modes):
    n = len(velocity)
    rows = np.empty((n, 14), dtype=np.float64)
    rows[:, :3] = pos
    rows[:, 3:6] = velocity
    rows[:, 6] = resistance
    rows[:, 7] = gravity
    rows[:, 8] = life
    rows[:, 9] = delay
    rows[:, 10] = -1 if split is None else split
    rows[:, 11:] = 0 if split is None else impulse
    params = _parameters(center, size, seconds, epoch, wind, turbulence, scale, cfg, carrier)
    if points.shape != (n, 65, 3):
        raise ValueError("Invalid trajectory buffer shape")
    status = solver(n, steps, rows, params, modes, points)
    if status:
        raise RuntimeError(f"OpenPyro transport returned status {status}")
    return points
