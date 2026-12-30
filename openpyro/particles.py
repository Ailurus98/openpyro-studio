"""Seeded motion studies for the Blender trail renderer, in normalized scene space."""

from math import cos, exp, pi, sin, sqrt, tau

import numpy as np

# Name, number of strokes, trail persistence. The order also defines the showcase.
PRESETS = {
    "Nishiki Kamuro": (320, 0.56),
    "Horse Tail": (174, 0.45),
    "Brocade Rain": (248, 0.41),
    "Silver Cascade": (210, 0.34),
    "Weeping Palm": (76, 0.58),
    "Ghost Shell": (190, 0.09),
    "Ghost Ring": (120, 0.055),
    "Double Ghost": (205, 0.07),
    "Fireflies": (150, 0.04),
    "Firefly Spiral": (142, 0.07),
    "Saturn": (204, 0.09),
    "Double Halo": (180, 0.075),
    "Orbitals": (192, 0.065),
    "Atom": (165, 0.13),
    "Corkscrew": (72, 0.32),
    "Bee Swarm": (96, 0.12),
    "Falling Leaves": (128, 0.09),
    "Spinners": (68, 0.19),
    "Serpents": (54, 0.26),
    "Dragon Tails": (32, 0.42),
    "Multi Break": (216, 0.15),
    "Split Stars": (132, 0.2),
    "Bouquet": (184, 0.22),
    "Cluster Pearls": (210, 0.065),
    "Crackle Cloud": (270, 0.06),
    "Pixel Heart": (122, 0.047),
    "Pixel Star": (125, 0.055),
    "Smiley": (148, 0.055),
    "Lotus": (185, 0.15),
    "Butterfly": (170, 0.09),
}
CASCADES, GHOSTS, RINGS, SWARMS, BREAKS, SHAPES = [
    tuple(PRESETS)[i : i + 5] for i in range(0, len(PRESETS), 5)
]


def outline(name, i, n, a):
    x, z = cos(a), sin(a)
    if name == "Pixel Heart":
        return sin(a) ** 3, (
            13 * cos(a) - 5 * cos(2 * a) - 2 * cos(3 * a) - cos(4 * a) + 2
        ) / 16
    if name == "Pixel Star":
        k = i * 10 / n

        def vertex(j):
            r = 0.43 if j % 2 else 1
            return r * cos(pi / 2 + j * pi / 5), r * sin(pi / 2 + j * pi / 5)

        return tuple(
            p + (q - p) * (k - int(k))
            for p, q in zip(vertex(int(k)), vertex(int(k) + 1))
        )
    if name == "Smiley":
        if i < 88:
            return cos(tau * i / 88), sin(tau * i / 88)
        if i < 112:
            return (0.34 if i % 2 else -0.34) + 0.08 * cos(i), 0.3 + 0.13 * sin(i)
        b = (i - 112) / 35 * pi
        return 0.58 * cos(b), -0.1 - 0.45 * sin(b)
    r = (
        0.64 + 0.33 * cos(7 * a - pi / 2)
        if name == "Lotus"
        else 0.25 + 0.85 * abs(sin(2 * a)) ** 0.8
    )
    return r * x, r * z


def paths(name, rng, gravity_scale=1.0, drag_scale=1.0, samples=range(49)):
    n, _ = PRESETS[name]
    for i in range(n):
        a = tau * i / n
        b = i * 2.39996
        h = 1 - 2 * (i + 0.5) / n
        r = sqrt(1 - h * h)
        x, y, z = r * cos(b), r * sin(b), h
        gravity = 0.28
        if name in CASCADES:
            pitch = rng.uniform(0.1, 1.1)
            if name == "Weeping Palm":
                b = round(b * 8 / tau) * tau / 8 + rng.uniform(-0.028, 0.028)
            x, y, z = cos(b) * cos(pitch), sin(b) * cos(pitch), sin(pitch)
            gravity = rng.uniform(1.13, 1.56)
            if name == "Horse Tail":
                x, y, z = 0.4 * x + 0.32, 0.4 * y, 0.75 + 0.26 * z
            if name == "Silver Cascade":
                x, y, z = x, 0.28 * y, 0.36 * z
            if name == "Brocade Rain":
                z += 0.26
        elif name in SHAPES:
            x, z = outline(name, i, n, a)
            y = 0.012 * sin(b)
            gravity = 0.045
        elif name in RINGS or name == "Ghost Ring":
            gravity = 0.055
            if name == "Saturn" and i % 2:
                x, y, z = 0.55 * x, 0.55 * y, 0.55 * z
            else:
                tilt = {
                    "Saturn": 1.26,
                    "Atom": 1.21,
                    "Orbitals": 0.9,
                    "Corkscrew": 0.32,
                }.get(name, 0.16)
                angle = {
                    "Atom": i % 3 * pi / 3,
                    "Orbitals": (i % 2) * 1.57,
                    "Saturn": 0.34,
                }.get(name, 0)
                radius = 0.62 if name == "Double Halo" and i % 2 else 1
                x, y, z = (
                    radius * cos(a),
                    radius * sin(a) * sin(tilt),
                    radius * sin(a) * cos(tilt),
                )
                x, z = x * cos(angle) - z * sin(angle), x * sin(angle) + z * cos(angle)
        elif name == "Falling Leaves":
            gravity = 1.08
        drag = rng.uniform(1.45, 2.15) * drag_scale
        scale = (
            rng.uniform(0.84, 1.08)
            if name not in SHAPES + RINGS and name != "Ghost Ring"
            else rng.uniform(0.996, 1.004)
        )
        phase = rng.uniform(0, tau)
        fall = gravity * gravity_scale * rng.uniform(0.88, 1.12)
        points = []
        decay = exp(-drag)
        if name in SWARMS:
            amp, freq = [
                (0.12, 28),
                (0.084, 16),
                (0.14, 32),
                (0.17, 14),
                (0.23, 8),
            ][SWARMS.index(name)]
        elif name in BREAKS:
            groups = [8, 22, 5, 10, 15][BREAKS.index(name)]
            direction = tau * (i % groups) / groups
            split = [0.38, 0.53, 0.28, 0.47, 0.62][BREAKS.index(name)]
            at_split = (1 - exp(-drag * split)) / (1 - decay)
            arm = [0.36, 0.21, 0.51, 0.2, 0.16][BREAKS.index(name)]
            ca, sa, depth = cos(direction), sin(direction), sin(3 * direction)
        for j in samples:
            t = j / 48
            # Integrated linear drag. Gravity approaches terminal velocity.
            current = exp(-drag * t)
            travel = (1 - current) / (1 - decay)
            drop = (drag * t + current - 1) / (drag + decay - 1)
            u, v, w = (
                x * travel * scale,
                y * travel * scale,
                z * travel * scale - fall * drop,
            )
            if name in SWARMS:
                theta = phase + t * freq
                u += amp * t * sin(theta)
                v += amp * t * cos(theta)
                w += amp * t * cos(theta if name == "Spinners" else 1.45 * theta)
            elif name in ("Firefly Spiral", "Corkscrew"):
                angle = t * (4 if name == "Firefly Spiral" else 8)
                u, w = u * cos(angle) - w * sin(angle), u * sin(angle) + w * cos(angle)
                if name == "Corkscrew":
                    u, w = 0.28 * u + 0.62 * t, 0.28 * w + 1.2 * t
            elif name in BREAKS:
                sub = max(0, (t - split) / (1 - split))
                reach = 0.72 * min(1, travel / at_split)
                spread = (1 - (1 - sub) ** 2) * arm
                u = reach * ca + x * spread
                v = 0.25 * reach * depth + y * spread
                w = reach * sa + z * spread - fall * drop
                if name == "Bouquet":
                    w += 0.57 * travel
            points.append((u, v, w))
        yield points


def emission(name, i, t, seed, lifetime=1.0):
    phase = i * 37.89 + seed * 0.73
    life = 0.88 + 0.115 * sin(phase)
    if name in SHAPES + RINGS or name in ("Ghost Shell", "Ghost Ring", "Double Ghost"):
        life = 0.995
    fade = min(1, max(0, (min(1, life * lifetime) - t) * 7))
    return emission_gain(name, phase, t), fade


def emission_gain(name, phase, t):
    """Evaluate brightness for one Blender vertex or a whole history."""
    batch = isinstance(t, np.ndarray)
    gain = 1.0
    if name in GHOSTS:
        cycles = [1, 1, 2, 3, 4][GHOSTS.index(name)]
        offset = phase if name.startswith("Firefl") else 0
        angle = t * tau * cycles * 1.58 + offset
        pulse = np.maximum(0, np.cos(angle)) if batch else max(0, cos(angle))
        gain = 0.002 + 2.3 * pulse**2
    if name in CASCADES or name == "Crackle Cloud":
        wave = np.sin if batch else sin
        gain = 0.12 + 2.7 * abs(wave(phase + t * 57)) ** 6
    if name in BREAKS:
        gain *= np.where(t < 0.33, 0.14, 1.4) if batch else (0.14 if t < 0.33 else 1.4)
    if name in SHAPES:
        gain *= 0.15 + 2.4 * (np.minimum(1, t * 2) if batch else min(1, t * 2))
    return gain


def preset_attributes(name, count, samples, seed, lifetime):
    """Blender point attributes in stroke-major order for the built-in presets."""
    index = np.arange(count)[:, None]
    time = np.arange(samples) / (samples - 1)
    phase = index * 37.89 + seed * 0.73
    life = 0.88 + 0.115 * np.sin(phase)
    if name in SHAPES + RINGS or name in ("Ghost Shell", "Ghost Ring", "Double Ghost"):
        life = 0.995
    fade = np.clip((np.minimum(1, life * lifetime) - time) * 7, 0, 1)
    light = (2.6 + 4 * (0.5 + 0.5 * np.sin(index * 117.1))) * (1 - 0.82 * time**3)
    light *= emission_gain(name, phase, time)
    energy = light * fade * fade * (3 - 2 * fade)
    return np.tile(time.astype("f"), count), energy.astype("f").ravel()
