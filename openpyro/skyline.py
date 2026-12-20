"""Seeded waterfront layout shared by the film renderer and Blender meshes."""

from random import Random


def blocks():
    rng = Random(745)
    for layer in range(3):
        x = -106.0
        while x < 106:
            w = rng.uniform(0.57, 2.03)
            y = 44 - 10 * layer + rng.uniform(-0.9, 0.9)
            h = rng.uniform(0.37, 2.68) * (1.75, 0.98, 0.48)[layer]
            if layer != 2 and rng.random() < 0.085:
                h *= 1.55
            office = rng.random() < 0.45
            glass = office and rng.random() < 0.7
            sections = [(x, 0.0, w, h)]
            if h > 1.7 and rng.random() < 0.56:
                sections.append((x + w * 0.13, h, w * 0.74, 0.1 * h))
                h *= 1.1
            if rng.random() < 0.82:
                sections.append(
                    (
                        x + w * rng.uniform(0.07, 0.6),
                        h,
                        w * 0.24,
                        rng.uniform(0.041, 0.155),
                    )
                )
            antenna = (
                rng.uniform(0.22, 0.72) if h > 1.4 and rng.random() < 0.36 else 0.0
            )
            windows = []
            step = 0.118 if office else 0.147
            for j in range(1, int(sections[0][3] / step)):
                busy = rng.random()
                if busy < 0.33:
                    continue
                hue = rng.choice((2, 3, 3)) if office else 2
                pitch = 0.085 if office else 0.126
                for i in range(1, int(w / pitch)):
                    if rng.random() < ((busy - 0.25) * 0.93 if office else 0.24):
                        windows.append(
                            (
                                x + i * pitch,
                                j * step,
                                0.063 if office else 0.04,
                                0.048 if office else 0.065,
                                hue if office or rng.random() < 0.84 else 3,
                                rng.uniform(0.18, 1),
                            )
                        )
            yield layer, y, sections, glass, office, antenna, windows
            x += w + rng.uniform(0.025, 0.33)


def cable(x):
    return 0.92 + 1.83 * (min(abs(abs(x) - 8.8), 8.8) / 8.8 - 1) ** 2


STATIONS = tuple(i * 3.2 for i in range(-4, 5))
