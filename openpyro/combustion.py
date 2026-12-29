"""Strip-relative envelope shared by the native volume and CPU ray marcher."""

from math import exp, sin
from typing import NamedTuple

from .simulation import smooth


class Jet(NamedTuple):
    front: float
    base: float
    fuel: float
    flash: float


def jet(kind, seed, u):
    """Leading edge, trailing edge, emission and ignition in cue space."""
    if not 0 <= u < 1:
        return Jet(0, 0, 0, 0)
    column = kind == "Flame Column"
    phase = seed * 1.197
    pulse = 0.066 * sin(34 * u + phase) + 0.052 * sin(73 * u - phase)
    flash = max(0, 1 - u / 0.044) ** 2
    rise = 1 - exp(-(((u + 0.012) / (0.154 if column else 0.116)) ** 1.55))
    front = rise * (0.98 + 0.16 * exp(-(((u - 0.24) / 0.12) ** 2)) + pulse)
    cutoff = 0.72 if column else 0.56
    base = 1.12 * max(0, u - cutoff) / (1 - cutoff)
    fuel = (0.98 + pulse) * smooth((1 - u) / 0.28)
    return Jet(front, base, fuel, flash)
