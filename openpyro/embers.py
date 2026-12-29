"""Time-local secondary strokes. Shared between Geometry Nodes and film.

See docs/spark-transport.md for the hierarchy and curl field references.
All times and positions are in cue space. No render state or sequential cache.
"""

from typing import NamedTuple

import numpy as np

from . import particles, simulation
from .paths import FANS, strokes
from .transport import curl as curl  # noqa: PLC0414 - re-export for existing callers
from .transport import mass_fraction, relax, wind_field

# Per-family emission budget, residual lifetime, fraction of continuous light.
PROFILES = {
    "Brocade Rain": (132, 0.28, 0.55),
    "Brocade Crown": (106, 0.24, 0.57),
    "Peony": (12, 0.078, 0.32),
    "Dahlia": (17, 0.11, 0.26),
    "Pistil": (21, 0.13, 0.30),
    "Chrysanthemum": (82, 0.19, 0.15),
    "Spider": (148, 0.22, 0.52),
    "Palm": (120, 0.23, 0.38),
    "Willow": (119, 0.30, 0.11),
    "Kamuro": (145, 0.29, 0.12),
    "Nishiki Kamuro": (128, 0.31, 0.09),
}
KNOTS = 6


class Fragments(NamedTuple):
    points: np.ndarray
    energy: np.ndarray
    heat: np.ndarray
    release: np.ndarray
    duration: np.ndarray
    radius: np.ndarray
    tail: np.ndarray


def generate(c, paths, density, turbulence, wind, seconds, variation=1.0):
    """Sample parent histories at irregular release times, then integrate offspring.

    A fixed candidate stream per primary keeps lower detail levels nested.
    Each row of the result is a short curve with its own start and duration.
    """
    if not density:
        return None
    kind = c["kind"]
    if kind in PROFILES:
        rate, persistence, _ = PROFILES[kind]
    elif kind in FANS or kind in ("Comet", "Fountain"):
        rate, persistence = 96, 0.20
    elif kind in particles.CASCADES or kind == "Waterfall Shell":
        rate, persistence = 82, 0.26
    else:
        rate, persistence = 29, 0.115
    parents = [p for p in paths if not p.birth]
    rng = np.random.default_rng([c["seed"], 0xB10550])
    count = len(parents)
    # Keep groups of hot and quiet spokes. Thin by a fixed priority per sample.
    priority = rng.random((count, rate))
    chance = rng.uniform(0.26, 1.0, (count, 1))
    i, j = np.nonzero(priority < density * chance)
    if len(i) == 0:
        return None

    # Index into full batches so changing density never moves surviving embers.
    def draw():
        return rng.random((count, rate))[i, j]

    # Spend part of the existing budget on short clusters near burnout.
    # Draw the cluster time once per parent, with a small offset per grain.
    age = 0.028 + 0.94 * draw()
    breakup = rng.uniform(0.69, 0.91, count)
    cinder = (draw() < 0.16 * variation) & (rng.random(count)[i] < 0.58)
    age[cinder] = breakup[i[cinder]] + 0.065 * (age[cinder] - 0.5)
    release = age * np.array([p.life for p in parents])[i]
    q = release * 64
    k = q.astype(int)
    f = q - k
    coords = np.asarray([p.points for p in parents])
    lum = np.asarray([p.energy for p in parents])
    a = coords[i, k]
    step = coords[i, k + 1] - a
    origin = a + f[:, None] * step
    gain = lum[i, k] * (1 - f) + lum[i, k + 1] * f
    radius = 0.28 + 0.60 * draw() ** 1.7
    radius[cinder] *= 0.74
    duration = np.minimum(
        1 - release, persistence * (0.38 + 0.95 * draw()) * (0.59 + radius)
    )
    duration[cinder] *= 0.55
    # The same flow field bends nearby fragments together before dispersion.
    pos = origin * c["size"] + np.array([c[x] for x in "xyz"])
    scale = min(0.95, seconds / max(c["size"], 0.5))
    air = wind_field(pos, release * seconds, wind, turbulence) * scale
    velocity = step * (64 * (0.06 + 0.32 * draw()))[:, None]
    scatter = np.stack([draw() + draw() - 1 for _ in range(3)], axis=1)
    velocity += scatter * (0.065 + 0.37 * draw()[:, None])
    velocity[cinder] += scatter[cinder] * 0.74
    u = np.linspace(0.0, 1.0, KNOTS)
    drag = (21 + 38 * draw()) * (0.51 / radius) ** variation
    points = np.empty((len(i), KNOTS, 3))
    points[:, 0] = origin
    dt = duration[:, None] / (KNOTS - 1)
    for knot in range(1, KNOTS):
        # Light fragments transfer momentum much faster than the hot parent.
        v0 = velocity.copy()
        velocity[:, 2] -= dt[:, 0] * 1.35 * c["gravity"]
        velocity = relax(
            velocity, air, drag[:, None] / mass_fraction((knot - 0.5) / (KNOTS - 1)), dt
        )
        velocity[:, 2] -= dt[:, 0] * 1.35 * c["gravity"]
        points[:, knot] = points[:, knot - 1] + dt * 0.5 * (v0 + velocity)
    # Short flare, independent delayed glints and a dim cooling tail.
    peak = (0.02 + 0.71 * draw() ** 3) * gain**0.69 * radius**1.4
    if kind in ("Willow", "Nishiki Kamuro", "Kamuro"):
        # Keep a bank of fine gold glitter visible during the descent.
        peak *= 1.45 + 2.35 * age**2
    peak[cinder] *= 3.6
    glint = np.exp(-(((u - 0.78 * draw()[:, None]) / 0.16) ** 2))
    energy = (
        peak[:, None]
        * (1 - u) ** 1.38
        * (0.64 + glint * (0.15 + draw()[:, None] * 3.4))
    )
    heat = 0.37 + 0.63 * (1 - (1 - u) ** 1.7) + 0.08 * (draw()[:, None] - 0.5) * (1 - u)
    tail = np.minimum(0.43, (0.006 + 0.009 * draw()) / duration)
    keep = peak > 0.001
    if not np.any(keep):
        return None
    return Fragments(
        *(
            np.ascontiguousarray(x[keep], dtype=np.float32)
            for x in (points, energy, heat, release, duration, radius, tail)
        )
    )


def guided(c, variation, turbulence, wind, seconds):
    """Retain authored turns and outlines, then let their grains separate."""
    kind = c["kind"]
    outline = kind in particles.SHAPES + particles.RINGS + ("Ring", "Ghost Ring")
    fan = kind in FANS
    jets = fan or kind in ("Fountain", "Comet")
    seed = c["seed"]
    guides = np.asarray(list(strokes(kind, seed, c["gravity"], c["drag"])))
    t = np.linspace(0, 1, 65)
    points = np.arange(guides.shape[1])
    center = np.array([c[k] for k in "xyz"])
    for i, guide in enumerate(guides):
        rng = simulation.stream(seed, 33000 + i)
        phase = rng.uniform(0, np.pi * 2)
        width = 1 + variation * rng.uniform(-0.39, 0.42)
        life = min(1, (0.83 + variation * rng.uniform(-0.24, 0.17)) * c["ember_life"])
        # Keep a short recognition window before gravity breaks the outline.
        # Saturn's inner shell loses speed sooner than the inclined outer ring.
        rate = 1.6 if jets else 2.15
        if outline:
            rate = 3.6 if kind == "Saturn" and i % 2 else 2.65
            life *= min(1, 2.15 / min(seconds, 3.0))
        rate *= 1 + variation * rng.uniform(-0.10, 0.12)
        q = 1 - (1 - t) ** rate
        xyz = np.column_stack([np.interp(q * points[-1], points, v) for v in guide.T])
        if outline:
            xyz *= 1 + variation * rng.uniform(-0.036, 0.036)
            xyz[:, 1] += q * variation * rng.uniform(-0.056, 0.056)
        # Air, gravity and residual momentum take over progressively. Sample
        # the common curl field in world coordinates, including on a seek.
        drift = np.maximum(0, t * min(seconds, 3.0) - (0.53 if outline else 0.18))
        drift = np.minimum(1.9, drift)
        field = wind_field(xyz * c["size"] + center, seconds * t, wind, turbulence)
        field += variation * np.array([rng.uniform(-0.33, 0.33) for _ in range(3)])
        xyz += field * (drift**1.45 / max(2, c["size"] * width))[:, None]
        if outline:
            xyz[:, 2] -= 0.22 * c["gravity"] * drift**2 / width
        if kind in particles.SWARMS:
            xyz[:, 0] += variation * t * 0.12 * np.sin(phase + q * 19 + 6 * t**2)
        age = t / life
        gain = width**1.7 * (1 + variation * rng.uniform(-0.41, 0.48))
        if fan:
            gain *= 3.5 if i % 13 == 0 else 0.17
        light = gain * np.clip((1 - age) * 4, 0, 1) ** 1.55
        light *= 1 + variation * (
            0.36 * np.sin(phase + 48 * t) + 0.21 * np.sin(98 * t - phase)
        )
        if kind in particles.PRESETS:
            light *= np.array([particles.emission(kind, i, v, seed)[0] for v in t])
        if kind in ("Strobe", "Glitter", "Crackling"):
            light *= 0.018 + 3.1 * np.maximum(0, np.sin(phase + 73 * t)) ** 4
        light *= np.clip(t * 55, 0, 1) * np.exp(-0.62 * age)
        tail = (0.065 if jets else 0.023) * (1 + variation * rng.uniform(-0.4, 0.36))
        yield simulation.Stroke(xyz, light, np.clip(age**1.6, 0, 1), width, tail, life)


def trails(c, variation, turbulence, density, wind=0.0, fps=48):
    """Preserve each guide while shifting light from solid lines to sparks."""
    seconds = (c["duration"] - 1) / fps
    if c["kind"] not in PROFILES:
        paths = list(guided(c, variation, turbulence, wind, seconds))
        return paths, generate(c, paths, density, turbulence, wind, seconds, variation)
    paths = list(
        simulation.animate(
            c["kind"],
            c["seed"],
            c["gravity"],
            c["drag"],
            c["ember_life"],
            variation,
            turbulence,
            center=tuple(c[k] for k in "xyz"),
            size=c["size"],
            seconds=seconds,
            wind=wind,
        )
    )
    if not density:
        return paths, None
    _, _, line = PROFILES[c["kind"]]
    # Changing a positive budget must never change the paths that survive.
    main = [p for p in paths if not p.birth]
    t = np.arange(65) / 64
    swept = np.asarray([p.points for p in main])
    result = []
    for index, p in enumerate(main):
        rng = simulation.stream(c["seed"], 120000 + index)
        stop = rng.uniform(0.55, 1.0) if rng.random() < 0.43 else 1.0
        stop = 1 - (1 - stop) * variation
        life = p.life * stop
        # Variable ignition and rapid early falloff. Small guide fragments
        # can go dark before their downstream spark clusters.
        onset = variation * rng.random() ** 3 * 0.049
        a = t / life
        fade = np.clip((1 - a) / 0.16, 0, 1)
        flicker = np.array([rng.random() for _ in t])
        modulation = 1 + variation * (flicker - 0.5) * 1.22
        light = np.array(p.energy) * modulation * fade**1.3
        light *= np.clip((t - onset) * 70 + 0.08, 0.0, 1.0)
        # Limit the combined light of overlapping spokes around ignition.
        light *= 0.68 + 0.86 * np.exp(-a * 4)
        light *= 1 - 0.88 * np.exp(-t * 19)
        heat = np.maximum(p.heat, np.clip((a - 0.09) / 0.88, 0, 1))
        tail = p.tail * (line * (0.63 + 1.46 * rng.random()))
        result.append(simulation.Stroke(swept[index], light, heat, p.width, tail, life))
    return result, generate(c, result, density, turbulence, wind, seconds, variation)
