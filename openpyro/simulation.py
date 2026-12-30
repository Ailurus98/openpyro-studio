"""Frame-independent visual simulation shared by Blender and the harbor film.

Coordinates are normalized to the artist's cue radius and time to the strip.
An immutable random stream per stroke makes sample order and scrubbing irrelevant.
"""

from math import cos, exp, sin, sqrt, tau
from random import Random
from typing import NamedTuple

import numpy as np

from . import native, physics, transport
from .paths import strokes


class Profile(NamedTuple):
    drag: float
    sag: float
    extent: float
    tail: float
    life: float
    burn: float
    warmth: float


PROFILES = {
    "Brocade Rain": Profile(2.55, 1.27, 1.04, 0.41, 0.98, 0.59, 0.92),
    "Brocade Crown": Profile(2.45, 0.82, 1.03, 0.38, 0.97, 0.63, 0.88),
    "Dahlia": Profile(2.42, 0.32, 0.97, 0.147, 0.83, 1.25, 0.10),
    "Peony": Profile(2.20, 0.25, 1, 0.055, 0.85, 1.6, 0.04),
    "Chrysanthemum": Profile(1.83, 0.40, 1.03, 0.23, 0.92, 1.08, 0.34),
    "Pistil": Profile(2.33, 0.22, 1.07, 0.105, 0.84, 1.35, 0.11),
    "Spider": Profile(2.95, 0.34, 1.04, 0.29, 0.80, 1.65, 0.32),
    "Willow": Profile(3.12, 1.64, 1.0, 0.34, 0.96, 0.51, 0.85),
    "Kamuro": Profile(2.93, 1.65, 1.02, 0.31, 0.975, 0.65, 0.92),
    "Nishiki Kamuro": Profile(2.76, 1.88, 1.07, 0.32, 0.99, 0.43, 1.0),
    "Palm": Profile(1.69, 1.22, 1.17, 0.40, 0.93, 0.84, 0.67),
}


class Stroke(NamedTuple):
    points: list
    energy: list
    heat: list
    width: float
    tail: float
    life: float
    birth: float = 0.0


def stream(seed, index):
    return Random((seed << 20) + index + 0x5EED)


def smooth(v):
    v = max(0.0, min(1.0, v))
    return v * v * (3 - 2 * v)


def animate(
    kind,
    seed,
    gravity=1.0,
    drag=1.0,
    lifetime=1.0,
    variation=0.82,
    turbulence=0.65,
    *,
    center=(0, 0, 0),
    size=4.0,
    seconds=1.8,
    wind=0.0,
    epoch=0.0,
    physical=False,
):
    """Integrate all stars together before emitting the timed curves."""
    style = PROFILES[kind]
    cfg = physics.options(kind)
    canopy = kind in ("Kamuro", "Nishiki Kamuro", "Willow", "Palm", "Brocade Rain")
    shell = stream(seed, 0)
    gap = shell.random() * tau
    tilt = shell.uniform(-0.09, 0.09) * variation
    deflected = shell.uniform(-0.055, 0.055) * variation
    lobe_phase = shell.random() * tau
    gap_height = shell.uniform(-0.75, 0.75)
    gap_radius = sqrt(1 - gap_height**2)
    guides = list(strokes(kind, seed, sample_index=4))
    if kind == "Spider":
        guides = guides * 2 + guides[:5]
    if kind == "Willow":
        # Fill the gaps between the original bearings with a second tier.
        guides += list(strokes(kind, seed + 1, sample_index=4))[::2]
    velocities, drag_gains, falls, properties = [], [], [], []
    for i, guide in enumerate(guides):
        rng = stream(seed, i + 1)
        x, y, z = guide[0]
        n = max(0.00001, sqrt(x * x + y * y + z * z))
        x, y, z = x / n, y / n, z / n
        if kind in ("Peony", "Chrysanthemum", "Dahlia", "Pistil", "Spider"):
            # Start each layer in equal solid angles. Bend nearby bearings
            # together so clusters survive expansion without duplicating rays.
            j, nstars = i, len(guides)
            if kind == "Pistil":
                inside = i % 3 == 0
                j, nstars = (
                    (i // 3, (len(guides) + 2) // 3)
                    if inside
                    else (i - (i + 2) // 3, len(guides) - (len(guides) + 2) // 3)
                )
            z = 1 - 2 * (j + 0.5 + rng.uniform(-0.38, 0.38) * variation) / nstars
            theta = j * 2.399963229728653 + gap + variation * rng.uniform(-0.16, 0.16)
            theta += variation * 0.115 * sin(6 * theta + 2 * z + lobe_phase)
            z += variation * 0.087 * (1 - z * z) * sin(8 * z + theta + lobe_phase)
            r = sqrt(max(0, 1 - z * z))
            x, y = r * cos(theta), r * sin(theta)
        if canopy:
            # The imported horizontal bearings survive. Vary elevation independently.
            h = max(0.0001, sqrt(x * x + y * y))
            pitch = (
                rng.uniform(0.19, 1.14) if kind != "Palm" else rng.uniform(0.57, 1.33)
            )
            x, y, z = x / h * cos(pitch), y / h * cos(pitch), sin(pitch)
            if kind in ("Kamuro", "Nishiki Kamuro"):
                z += 0.12
        sector = x * cos(gap) + y * sin(gap)
        # Thin a cap at a different elevation on each shell.
        if canopy:
            sparse = sector > 0.73 and z < 0.65
        else:
            sparse = sector * gap_radius + z * gap_height > 0.85
        skip = rng.random()
        if skip < variation * (
            0.78 if sparse else (cfg["missing"] if physical else 0.046)
        ):
            continue
        speed = style.extent * (
            1
            + variation
            * (
                rng.uniform(-0.275, 0.20) * cfg["speed_spread"] / 0.09
                + 0.079 * sin(4 * sector + gap)
            )
        )
        if kind == "Pistil" and i % 3 == 0:
            speed *= 0.435
        x += variation * rng.uniform(-0.08, 0.08) + deflected
        y += variation * rng.uniform(-0.085, 0.085)
        z += variation * rng.uniform(-0.065, 0.065) + tilt * x
        resistance = (
            (0.83 if canopy else 1.0)
            * (1.18 + style.drag * 0.176)
            * drag
            * (1 + variation * rng.uniform(-0.19, 0.21))
        )
        falls.append((1.2 if canopy else 1.0) * (1.96 + 2.62 * style.sag) * gravity)
        norm = max(1.0e-6, sqrt(x * x + y * y + z * z))
        impulse = (1.13 if canopy else 1.0) * (3.56 + 0.21 * style.drag) * speed / norm
        if kind == "Chrysanthemum":
            # The break has two populations. Small spall stops close to
            # the center while the outer stars spend most of their speed
            # in the first quarter of the flight.
            spall = i % 5 == 0
            impulse *= 1.65 if spall else 3.03
            resistance *= 2.15 if spall else 1.78
        velocities.append((x * impulse, y * impulse, z * impulse))
        life = (
            style.life
            + variation * rng.uniform(-0.18, 0.12) * cfg["life_spread"] / 0.22
        )
        if rng.random() < 0.14:
            life *= 1 - variation * rng.uniform(0.27, 0.61)
        life = min(1.0, life * lifetime)
        phase = rng.random() * tau
        rate = rng.uniform(18, 57)
        grain = rng.random()
        width = 1 + variation * (grain - 0.43) * 1.14
        if kind == "Chrysanthemum":
            resistance /= width**0.35
            if spall:
                width *= 0.65
                life *= 0.44
        # Cross-section grows more slowly than mass. Thin willow strands
        # follow the air sooner, thick ones retain more downward momentum.
        drag_gains.append(
            resistance
            / width ** ((0.86 if canopy else 0.18) * cfg["mass_spread"] / 0.35)
        )
        properties.append((rng, life, phase, rate, width))
    samples = np.random.default_rng([seed, 657]).uniform(-1, 1, (len(properties), 4))
    delay = np.minimum(
        0.05, cfg["delay"] * (0.5 + 0.5 * samples[:, 0]) ** 2 * variation / seconds
    )
    if physical:
        # Convected finite source with angular velocity about the shell axis.
        velocities = np.asarray(velocities)
        velocities[:, :2] += cfg["spin"] * samples[:, [2, 1]] * [-1, 1]
    solved = transport.solve(
        velocities,
        drag_gains,
        falls,
        [p[1] for p in properties],
        center,
        size,
        seconds,
        wind,
        turbulence,
        onset=delay if physical else None,
        source=0.012 * variation * samples[:, 1:] if physical else None,
        epoch=epoch,
        steps=cfg["steps"],
    )
    for track, onset, (rng, life, phase, rate, width) in zip(solved, delay, properties):
        power = width**1.8 * (1 + variation * rng.uniform(-0.45, 0.51))
        tail = style.tail * (1 + variation * rng.uniform(-0.71, 0.48))
        if rng.random() < variation * 0.16:
            tail *= 0.23
        stutter = rng.random() < variation * (0.42 if canopy else 0.15)
        # Each dying star has its own intermittent fuel pockets. Sample once
        # on the curve so both renderers interpolate the same brief glints.
        sputter = rng.random() < variation * (0.76 if canopy else 0.44)
        fade = rng.uniform(0.09, 0.29) if sputter else (0.31 if canopy else 0.19)
        pts = list(map(tuple, track.tolist()))
        energy, heat = [], []
        if physical:
            # Smooth correlated fuel fluctuations in seconds. Keep these
            # separate from the stream that selects flight parameters.
            knots = max(3, min(65, round(11 * seconds)))
            fluct = np.interp(
                np.linspace(0, 1, 65),
                np.linspace(0, 1, knots),
                [rng.random() for _ in range(knots)],
            )
            if native.burn is not None:
                energy, heat = native.radiance(
                    fluct, rng, sputter, life, power, variation, stutter, fade,
                    style.burn, onset, seconds, cfg["ignition"],
                )
                yield Stroke(pts, energy, heat, width, tail, life)
                continue
        for step in range(65):
            t = step / 64
            a = t / life
            flick = (
                0.5 + 0.31 * sin(rate * t + phase) + 0.19 * sin(2.65 * rate * t - phase)
            )
            if physical:
                flick = fluct[step]
            modulation = (0.21 + 1.28 * flick) if stutter else (0.64 + 0.63 * flick)
            if stutter:
                modulation *= 0.04 + 1.6 * smooth((flick - 0.26) * 2.5)
            brightness = power * (1 + variation * (modulation - 1))
            if sputter and 0.64 < a < 1:
                pulse = 0.055 + 4.2 * rng.random() ** 4
                brightness *= 1 + variation * smooth((a - 0.64) / 0.2) * (pulse - 1)
            brightness *= exp(-style.burn * a) * smooth((1 - a) / fade)
            if physical:
                brightness *= smooth((t - onset) * seconds / cfg["ignition"])
            energy.append(brightness)
            heat.append(smooth((a - 0.12) / 0.78))
        yield Stroke(pts, energy, heat, width, tail, life)
        if physical:
            continue
        # Detached, short-lived cinders inherit a little velocity at release.
        if rng.random() < variation * (0.58 if canopy else 0.24):
            j = int(life * rng.uniform(0.23, 0.76) * 64)
            vx, vy, vz = [
                (q - r) * rng.uniform(11, 27) + rng.uniform(-0.41, 0.41)
                for q, r in zip(pts[j], pts[j - 1])
            ]
            dust = []
            embers = []
            duration = rng.uniform(0.09, 0.21)
            for step in range(65):
                t = max(0, (step - j) / 64)
                travel = (1 - exp(-9 * t)) / 9
                dust.append(
                    (
                        pts[j][0] + vx * travel,
                        pts[j][1] + vy * travel,
                        pts[j][2] + vz * travel - t * t * 2 * gravity,
                    )
                )
                embers.append(
                    0.0 if step <= j else power * 0.67 * max(0, 1 - t / duration) ** 2
                )
            yield Stroke(
                dust,
                embers,
                [0.82] * 65,
                width * 0.46,
                0.021,
                min(1.0, j / 64 + duration),
                j / 64,
            )


def platform(x):
    return max(-4, min(4, round(x / 3.2))) * 3.2


def ascent(center, seed, origin=None):
    """Visual link between a floating stage and the first point of the burst."""
    x, y, z = center
    ox, oy, oz = origin if origin is not None else (platform(x), 0, 0.18)
    r = stream(seed, 91000)
    dx, dy = r.uniform(-0.52, 0.52), r.uniform(-0.33, 0.33)
    duration = r.uniform(0.86, 1.26)
    phase = r.random() * tau
    points = []
    for i in range(65):
        t = i / 64
        arc = 4 * t * (1 - t)
        points.append(
            (
                ox * (1 - t) + x * t + arc * (dx + 0.047 * sin(phase + 14 * t)),
                oy * (1 - t) + y * t + arc * (dy + 0.047 * cos(phase + 14 * t)),
                oz + (z - oz) * t * (1.94 - 0.94 * t),
            )
        )
    points[-1] = tuple(center)
    return points, duration
