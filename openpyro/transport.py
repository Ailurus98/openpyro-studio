"""Normalized show-space integration. Time is scaled to the authored strip."""

from math import sqrt
from random import Random
import numpy as np


def modes():
    """A(x,t) = sum a cos(k.x + wt + p) / |k|. Its curl has no sources."""
    rng = Random((49 << 20) + 862 + 0x5EED)
    rows = []
    for scale, weight in ((1.28, 0.67), (3.57, 0.42), (9.21, 0.22)):
        for _ in range(4):
            k = np.array([rng.gauss(0, 1) for _ in range(3)])
            k *= scale / sqrt(k @ k)
            a = np.array([rng.gauss(0, 1) for _ in range(3)])
            v = np.cross(a, k)
            v *= weight / sqrt(v @ v)
            rows.append(
                [*k, rng.uniform(-1, 1) * sqrt(scale), rng.uniform(0, 6.28), *v]
            )
    return np.array(rows)


MODES = modes()


def curl(pos, time):
    """Evaluate a divergence-free velocity at one or many world positions."""
    x, y, z = np.moveaxis(np.asarray(pos), -1, 0)
    v = np.zeros_like(pos, dtype=float)
    for k, l, m, w, phase, a, b, c in MODES:
        s = np.sin(x * k + y * l + z * m + w * time + phase)
        v[..., 0] += a * s
        v[..., 1] += b * s
        v[..., 2] += c * s
    return v


def wind_field(position, seconds, wind, turbulence):
    air = curl(position, seconds) * (0.33 * turbulence)
    air[..., 0] += wind * (0.74 + 0.035 * position[..., 2])
    air[..., 1] += 0.13
    return air


def mass_fraction(burn):
    # A finite inert residue avoids a singularity at extinction.
    return 0.21 + 0.79 * np.maximum(0, 1 - burn) ** 1.35


def relax(velocity, air, coefficient, dt):
    """Exact quadratic relaxation for frozen air over one split step."""
    relative = velocity - air
    speed = np.sqrt((relative * relative).sum(axis=-1, keepdims=True))
    return air + relative / (1 + dt * coefficient * speed)


def solve(velocity, resistance, gravity, life, center, size, seconds, wind, turbulence):
    """Split gravity around drag. Exchange momentum through a local 3D grid.

    Keep 65 evenly timed samples so retiming a strip needs no sequential cache.
    Feedback is local to this burst. Other bursts share the ambient field.
    """
    v = np.asarray(velocity, dtype=float)
    pos = np.zeros_like(v)
    points = np.zeros((len(v), 65, 3))
    coefficient = np.asarray(resistance)[:, None]
    g = np.asarray(gravity)
    end = np.asarray(life)[:, None]
    dt = 1 / 128
    wakes = np.zeros((13**3, 3))
    # Bound the normalized coupling on tiny or very long artistic cues.
    scale = min(0.95, seconds / max(size, 0.5))
    for i in range(128):
        t = (i + 0.5) * dt
        if i % 4 == 0:
            air = wind_field(pos * size + center, seconds * t, wind, turbulence) * scale
        indices = np.clip(np.floor(4 * pos + 6.5).astype(int), 0, 12)
        cells = indices @ np.array([169, 13, 1])
        local = air + wakes[cells]
        # Rising hot gas carries the slowest stars upward near the core.
        local[:, 2] += 0.15 * np.exp(-4 * (pos * pos).sum(1) - 2 * t)
        mass = mass_fraction(t / end)
        before = v.copy()
        v[:, 2] -= g * (dt * 0.5)
        moved = relax(v, local, coefficient / mass, dt)
        wakes *= 0.93
        np.add.at(wakes, cells, (v - moved) * mass * (t < end) * 0.065)
        np.clip(wakes, -0.29, 0.29, out=wakes)
        moved[:, 2] -= g * (dt * 0.5)
        pos += (before + moved) * (dt * 0.5)
        v = moved
        if i % 2:
            points[:, i // 2 + 1] = pos
    return points
