"""Normalized show-space integration. Time is scaled to the authored strip."""

from math import sqrt
from random import Random

import numpy as np

from . import native, physics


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
    # Primary trajectories repeatedly evaluate small batches. Form all mode
    # phases together there, but keep fragment clouds at O(N) scratch space.
    if x.size <= 1024:
        k, l, m, w, phase = MODES[:, :5].T
        angles = x[..., None] * k + y[..., None] * l + z[..., None] * m
        angles += np.asarray(time)[..., None] * w
        angles += phase
        np.sin(angles, out=angles)
        return np.einsum("...m,mc->...c", angles, MODES[:, 5:])
    v = np.zeros_like(pos, dtype=float)
    for k, l, m, w, phase, a, b, c in MODES:
        s = np.sin(x * k + y * l + z * m + w * time + phase)
        v[..., 0] += a * s
        v[..., 1] += b * s
        v[..., 2] += c * s
    return v


def wind_field(position, seconds, wind, turbulence):
    air = curl(position, seconds) * (0.33 * turbulence)
    cfg = physics.options()
    x, y, z = np.moveaxis(position, -1, 0)
    theta = np.deg2rad(cfg["direction"])
    gust = cfg["gust"] * np.sin(
        0.19 * x + 0.13 * y - 0.79 * seconds + np.sin(0.21 * seconds)
    )
    speed = wind * (0.74 + cfg["shear"] * np.maximum(0, z)) * (1 + gust)
    air[..., 0] += speed * np.cos(theta)
    air[..., 1] += speed * np.sin(theta)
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


def solve(
    velocity,
    resistance,
    gravity,
    life,
    center,
    size,
    seconds,
    wind,
    turbulence,
    *,
    onset=None,
    source=None,
    epoch=0.0,
    steps=128,
    split=None,
    impulse=None,
    carry=True,
):
    """Split gravity around drag. Exchange momentum through a local 3D grid.

    Keep 65 evenly timed samples so retiming a strip needs no sequential cache.
    Feedback is local to this burst. Other bursts share the ambient field.
    """
    v = np.array(velocity, dtype=float, copy=True)
    pos = np.zeros_like(v)
    points = np.zeros((len(v), 65, 3))
    coefficient = np.array(resistance, dtype=float, copy=True)[:, None]
    g = np.asarray(gravity)
    end = np.asarray(life)[:, None]
    if steps < 64 or steps % 64:
        raise ValueError("steps must be a multiple of 64")
    # High sample counts opt into substepping on long cinematic strips.
    # Preserve the authored cache resolution and bound work on long cues.
    if steps >= 384:
        steps = max(steps, min(1024, 64 * int(np.ceil(seconds * 120 / 64))))
    stride = steps // 64
    dt = 1 / steps
    if source is not None:
        pos[:] = source
        points[:, 0] = pos
    delay = np.zeros(len(v)) if onset is None else onset
    carrier = np.array([0.11 * wind, 0.028, 0.16]) * seconds / max(0.5, size)
    if not carry:
        carrier[:] = 0
    if onset is not None:
        v += carrier
    # Normalized g = 9.81 * seconds**2 / metres_per_radius. The authored
    # gravity array already includes this cue-specific conversion.
    if split is not None:
        split = np.asarray(split)
        impulse = np.asarray(impulse)
    # Bound the normalized coupling on tiny or very long artistic cues.
    scale = min(0.95, seconds / max(size, 0.5))
    if native.solver is not None and 0 < len(v) <= 100000 and steps <= 1024:
        return native.integrate(
            points, steps, pos, v, coefficient[:, 0], g, end[:, 0], delay,
            split, impulse, center, size, seconds, epoch, wind, turbulence,
            scale, carrier, physics.options(), MODES,
        )
    wakes = np.zeros((13**3, 3))
    cell_stride = np.array([169, 13, 1])
    decay = 0.93 ** (128 * dt)
    for i in range(steps):
        t = (i + 0.5) * dt
        if i % (2 * stride) == 0:
            air = (
                wind_field(pos * size + center, epoch + seconds * t, wind, turbulence)
                * scale
            )
        # Negative coordinates are clamped to zero, so truncation and
        # floor select the same cell after clipping.
        indices = (4 * pos + 6.5).astype(int)
        np.clip(indices, 0, 12, out=indices)
        cells = indices @ cell_stride
        local = air + wakes[cells]
        # Rising hot gas carries the slowest stars upward near the core.
        local[:, 2] += 0.15 * np.exp(-4 * (pos * pos).sum(1) - 2 * t)
        active = np.clip((i + 1) * dt - delay, 0, dt)
        mass = mass_fraction(np.maximum(0, t - delay[:, None]) / end)
        if split is not None:
            # Split the integration interval at the exact branching event.
            # Before the event siblings share the same state, including drag.
            hit = (i * dt <= split) & (split < (i + 1) * dt)
            if hit.any():
                pre = split[hit] - i * dt
                prior = v[hit].copy()
                half = 0.5 * g[hit] * pre
                v[hit, 2] -= half
                v[hit] = relax(
                    v[hit],
                    local[hit],
                    coefficient[hit] / mass[hit] ** 0.72,
                    pre[:, None],
                )
                v[hit, 2] -= half
                pos[hit] += (prior + v[hit]) * (0.5 * pre[:, None])
                v[hit] += impulse[hit]
                active[hit] -= pre
                coefficient[hit] *= 1.55
        half = g * (active * 0.5)
        before = v.copy()
        v[:, 2] -= half
        moved = relax(v, local, coefficient / mass**0.72, active[:, None])
        wakes *= decay
        np.add.at(wakes, cells, (v - moved) * mass * (t < end) * 0.065)
        np.clip(wakes, -0.29, 0.29, out=wakes)
        moved[:, 2] -= half
        pos += (before + moved) * (0.5 * active[:, None])
        if carry and onset is not None:
            pos += np.clip(delay - i * dt, 0, dt)[:, None] * carrier
        v = moved
        if (i + 1) % stride == 0:
            points[:, (i + 1) // stride] = pos
    return points
