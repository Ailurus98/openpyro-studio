"""Seeded artistic path sampling in local design space."""

import gzip
import struct
from functools import lru_cache
from math import cos, pi, sin, sqrt
from pathlib import Path
from random import Random

from . import particles

IMPORTED = ("Kamuro", "Dahlia", "Pistil", "Spider")


@lru_cache(maxsize=len(IMPORTED))
def motion_clip(kind):
    """Load local XYZ samples of the MIT-licensed animations in motion/."""
    if kind not in IMPORTED:
        raise ValueError("Unknown animation clip")
    data = gzip.decompress(
        (Path(__file__).parent / "motion" / (kind + ".bin.gz")).read_bytes()
    )
    stride = 33 * 6
    if len(data) % stride:
        raise ValueError("Truncated OpenPyro motion clip")
    return tuple(
        tuple(struct.iter_unpack("<hhh", data[k : k + stride]))
        for k in range(0, len(data), stride)
    )


COUNTS = {
    "Peony": 126,
    "Chrysanthemum": 186,
    "Willow": 145,
    "Palm": 26,
    "Ring": 108,
    "Crossette": 56,
    "Strobe": 90,
    "Glitter": 210,
    "Fountain": 95,
    "Comet": 23,
    "Crackling": 155,
}


FANS = ("Gold Fan", "Silver Arches")
CROWNS = ("Waterfall Shell", "Brocade Crown")


def fan_paths(kind, rng, samples=range(41)):
    # A coherent leading stroke surrounded by a widening spray of cinders.
    arches = kind == "Silver Arches"
    for arm in range(-4, 5):
        angle = arm * (0.29 if arches else 0.235)
        reach = rng.uniform(0.94, 1.06)
        depth = rng.uniform(-0.14, 0.14)
        for index in range(13):
            scatter = 0 if not index else rng.uniform(0.006, 0.047)
            phase = rng.random() * 2 * pi
            speed = reach * (rng.uniform(0.77, 1) if index else 1)
            points = []
            for j in samples:
                t = j / 40
                f = speed * t * (1.45 - 0.34 * t)
                spread = scatter * t**1.4
                points.append(
                    (
                        sin(angle) * f + spread * cos(phase),
                        depth * f + spread * sin(phase),
                        cos(angle * 0.73) * f
                        - (0.57 if arches else 0.21) * t * t
                        - spread,
                    )
                )
            yield points


def crown_paths(kind, rng, samples=range(41)):
    lace = kind == "Brocade Crown"
    for i in range(156 if lace else 96):
        a = i * 2.39996 + rng.uniform(-0.08, 0.08)
        h = rng.uniform(-0.64, 1) if lace else rng.uniform(0.36, 0.92)
        r = sqrt(1 - h * h) * rng.uniform(0.77, 1.05)
        fall = rng.uniform(0.55, 0.95) if lace else rng.uniform(0.84, 1.18)
        points = []
        for j in samples:
            t = j / 40
            f = 1 - (1 - t) ** 1.85
            theta = a + 0.045 * t * sin(8 * t + a)
            points.append(
                (r * cos(theta) * f, r * sin(theta) * f, h * f - fall * t * t)
            )
        yield points


def strokes(kind, seed, gravity=1.0, drag=1.0, *, sample_index=None):
    """Generate full guides or one requested sample per guide with identical RNG."""

    def samples(count):
        indices = range(count)
        return indices if sample_index is None else (indices[sample_index],)

    rng = Random(seed)
    if kind in particles.PRESETS:
        yield from particles.paths(kind, rng, gravity, drag, samples(49))
        return
    if kind in FANS:
        yield from fan_paths(kind, rng, samples(41))
        return
    if kind in CROWNS:
        yield from crown_paths(kind, rng, samples(41))
        return
    if kind in IMPORTED:
        angle = rng.uniform(0, 2 * pi)
        ca, sa = cos(angle) / 15000, sin(angle) / 15000
        clip = motion_clip(kind)
        indices = samples(33)
        for i, path in enumerate(clip):
            if kind == "Spider" and i % 9:
                continue
            if kind == "Kamuro" and i % 2:
                continue
            if kind == "Kamuro":
                yield [
                    (x * ca - y * sa, x * sa + y * ca, z / 15000 - 0.85 * (j / 32) ** 2)
                    for j in indices
                    for x, y, z in (path[j],)
                ]
                continue
            if kind == "Pistil":
                x, y, z = path[-1]
                norm = max(1, (x * x + y * y + z * z) ** 0.5)
                radius = (0.48 if i % 3 == 0 else 1.15) * (1 + 0.035 * sin(i * 91))
                yield [
                    (
                        (x * ca - y * sa) * 15000 / norm * radius * j / 32,
                        (x * sa + y * ca) * 15000 / norm * radius * j / 32,
                        z / norm * radius * j / 32,
                    )
                    for j in indices
                ]
                continue
            selected = path if sample_index is None else (path[sample_index],)
            yield [(x * ca - y * sa, x * sa + y * ca, z / 15000) for x, y, z in selected]
        return
    count = COUNTS[kind]
    indices = samples(19)
    for i in range(count):
        a = 2 * pi * rng.random()
        h = rng.uniform(-1, 1)
        r = sqrt(1 - h * h)
        dx, dy, dz = r * cos(a), r * sin(a), h
        bend = 0.24
        if kind == "Ring":
            a = 2 * pi * i / count
            dx, dy, dz = cos(a), 0.26 * sin(a), 0.965 * sin(a)
            bend = 0.06
        elif kind in ("Willow", "Palm"):
            h = rng.uniform(0.04, 0.93)
            dx, dy, dz = sqrt(1 - h * h) * cos(a), sqrt(1 - h * h) * sin(a), h + 0.42
            bend = 1.35 if kind == "Willow" else 0.89
        elif kind in ("Fountain", "Comet"):
            spread = rng.uniform(0.04, 0.55 if kind == "Fountain" else 0.10)
            dx, dy, dz = spread * cos(a), spread * sin(a), rng.uniform(0.9, 1.7)
            if kind == "Comet":
                dx += 0.52
            bend = 0.58
        speed = rng.uniform(0.82, 1.12) if kind != "Ring" else rng.uniform(0.97, 1.03)
        phase = rng.uniform(0, 2 * pi)
        branches = (-1, 1) if kind == "Crossette" else (0,)
        for branch in branches:
            points = []
            for j in indices:
                t = j / 18
                f = speed * (1.55 * t - 0.55 * t * t)
                split = branch * max(0, t - 0.62) * 0.65
                wiggle = (
                    sin(phase + 11 * t)
                    * t
                    * t
                    * (0.04 if kind in ("Crackling", "Glitter") else 0.012)
                )
                points.append(
                    (
                        dx * f + split * cos(a + pi / 2) + wiggle,
                        dy * f + split * sin(a + pi / 2),
                        dz * f - bend * t * t,
                    )
                )
            yield points
