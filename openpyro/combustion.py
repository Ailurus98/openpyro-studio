"""Strip-relative envelope shared by the native volume and CPU ray marcher."""

from math import exp, sin
from typing import NamedTuple

import numpy as np

from . import physics, transport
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
    # Source cuts off before the tip. The trailing front consumes the
    # detached volume, with only the last traces cooling at the strip end.
    fuel = (0.98 + pulse) * smooth((1 - u) / 0.22)
    return Jet(front, base, fuel, flash)


def parcel(h, t, radial, roll, tear, micro, mixing, buoyancy, cooling, breakup):
    """Characteristic approximation in jet heights per cue. Local gas state."""
    momentum = 2.3 * exp(-1.9 * h)
    entrained = 1 - exp(-2.6 * h)
    velocity = momentum + buoyancy * entrained * (0.83 + 0.16 * roll)
    age = h / max(0.6, 1.12 + 0.39 * velocity)
    strain = breakup * (0.23 * roll + 0.18 * tear + 0.10 * micro)
    dilution = max(0.0, 0.26 * radial + 0.28 * entrained + 0.12 * mixing)
    # Each inlet packet carries a distinct mixture fraction.
    strain += 0.06 * breakup * sin(37 * (t - age) + 2 * roll + micro)
    progress = min(1.0, max(0.0, age * (0.96 + dilution) - strain * 0.32))
    fuel = max(0.0, 1 - progress) * max(0.0, 1 - 0.64 * dilution + strain)
    reaction = min(1.0, fuel * (1.64 + 0.26 * mixing))
    heat = min(
        1.0, max(0.0, 0.23 + 0.70 * reaction - 0.46 * cooling * age + 0.48 * strain)
    )
    soot = progress * (1 - reaction) * exp(-0.8 * age)
    return velocity, age, progress, fuel, reaction, heat, soot


def jet_cache(c, fps, wind, turbulence, count):
    """Return local, anisotropic nozzle coordinates for both renderers."""
    cfg = physics.options(c["kind"])
    count = min(count, cfg["per_effect"], physics.allowance(c["kind"]))
    physics.spend(count)
    if count == 0:
        return np.empty((0, 65, 3)), np.empty(0), np.empty(0), np.empty(0)
    rng = np.random.default_rng([c["seed"], 208])
    release, life, angle, speed, height, strength, spread = rng.random((count, 7)).T
    duration = c["duration"] / fps
    origin = np.array([c[k] for k in "xyz"])
    radius = c["width"] / c["size"]
    dx, dy = np.cos(angle * np.pi * 2), np.sin(angle * np.pi * 2)
    r = (0.1 + 0.38 * height) * radius
    source = np.column_stack(
        (r * dx, r * dy, 0.06 + height * 0.53 * np.minimum(1, release * 6))
    )
    outward = radius * (0.7 + 2.1 * spread)
    velocity = np.column_stack(
        (outward * dx, outward * dy, 1.8 * speed + 0.43 + 0.35 * cfg["buoyancy"])
    )
    birth = 0.09 + release * 0.72
    span = (0.10 + 0.4 * life) * cfg["spark_life"] / cfg["cooling"]
    points = transport.solve(
        velocity,
        (0.65 + spread) * c["drag"],
        np.full(count, 2 * c["gravity"]),
        span,
        origin,
        c["size"],
        duration,
        wind,
        turbulence,
        onset=birth,
        source=source,
        epoch=(c["start"] - 1) / fps,
        steps=cfg["steps"],
        carry=False,
    )
    points[:, :, :2] /= radius
    return points, birth, span, strength


def exhaust(c, fps, count):
    """Stratified spent-fuel samples for the persistent smoke field."""
    cfg = physics.options(c["kind"])
    rng = np.random.default_rng([c["seed"], 155])
    for i in range(count):
        u = (i + rng.random()) / count
        state = jet(c["kind"], c["seed"], u)
        height = max(state.base, state.front * rng.uniform(0.45, 0.96))
        x, y = rng.normal(0, 0.24, 2)
        v, _, _, _, _, _, soot = parcel(
            height,
            u,
            np.hypot(x, y) * 2,
            *rng.uniform(-1, 1, 4),
            cfg["buoyancy"],
            cfg["cooling"],
            cfg["breakup"],
        )
        yield u, x, y, height, v, cfg["transition"] * min(1, 0.14 + 2.8 * soot)
