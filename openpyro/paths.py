"""Seeded artistic path sampling in local design space."""

from math import sin, cos, pi, sqrt
from random import Random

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


def strokes(kind, seed):
    rng = Random(seed)
    count = COUNTS[kind]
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
            for j in range(19):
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
