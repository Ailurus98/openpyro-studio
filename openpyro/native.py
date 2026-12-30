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
        solve = ctypes.CDLL(str(Path(__file__).resolve().with_name(name))).openpyro_solve_v1
    except (OSError, AttributeError):
        return None
    array = np.ctypeslib.ndpointer
    solve.argtypes = [
        ctypes.c_size_t,
        ctypes.c_size_t,
        array(np.float64, ndim=2, flags="C_CONTIGUOUS, ALIGNED"),
        array(np.float64, shape=(16,), flags="C_CONTIGUOUS, ALIGNED"),
        array(np.float64, shape=(12, 8), flags="C_CONTIGUOUS, ALIGNED"),
        array(np.float64, ndim=3, flags="C_CONTIGUOUS, ALIGNED, WRITEABLE"),
    ]
    solve.restype = ctypes.c_int
    return solve


solver = _load()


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
    theta = np.deg2rad(cfg["direction"])
    params = np.array([
        *center, size, seconds, epoch, wind, turbulence, cfg["gust"], cfg["shear"],
        np.cos(theta), np.sin(theta), scale, *carrier,
    ], dtype=np.float64)
    if points.shape != (n, 65, 3):
        raise ValueError("Invalid trajectory buffer shape")
    status = solver(n, steps, rows, params, modes, points)
    if status:
        raise RuntimeError(f"OpenPyro transport returned status {status}")
    return points
