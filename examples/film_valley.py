"""World-locked scenery and reflections for a wide rolling camera."""

from math import exp

import cv2 as cv
import numpy as np
from numba import njit, prange

from examples.film import H, W, splat
from examples.film_smoke import NOISE, noise


def project(points, cam):
    eye, axes, f = cam
    q = (points - eye) @ axes.T
    depth = q[:, 2]
    return q[:, :2] * (f / depth.clip(0.08))[:, None] + (W / 2, H / 2), depth


@njit(cache=True)
def dots(buf, xy, depth, colors):
    for i in range(len(xy)):
        if depth[i] > 0:
            splat(buf, xy[i, 0], xy[i, 1], colors[i, 0], colors[i, 1], colors[i, 2])


@njit(cache=True, parallel=True)
def floor(eye, axes, f, lights, tex, t):
    # Intersect a rough, wet surface. Illuminate in world space and project
    # the virtual image of each source through the rippled reflection lobe.
    buf = np.zeros((H // 2, W // 2, 3), np.float32)
    for j in prange(H // 2):
        sy = (2 * j + 1 - H / 2) / f
        for i in range(W // 2):
            sx = (2 * i + 1 - W / 2) / f
            dz = axes[2, 2] + axes[0, 2] * sx + axes[1, 2] * sy
            if dz >= -0.001:
                continue
            d = -eye[2] / dz
            dx = axes[2, 0] + axes[0, 0] * sx + axes[1, 0] * sy
            dy = axes[2, 1] + axes[0, 1] * sx + axes[1, 1] * sy
            x, y = eye[0] + dx * d, eye[1] + dy * d
            haze = exp(-d * 0.017)
            buf[j, i, 0] = 0.00095 + (1 - haze) * 0.0025
            buf[j, i, 1] = 0.00165 + (1 - haze) * 0.0033
            buf[j, i, 2] = 0.0035 + (1 - haze) * 0.006
            if d > 48:
                continue
            rough = noise(tex, x * 1.8, y * 8, t * 0.92)
            grain = noise(tex, x * 12, y * 39, t * 1.2)
            glint = 0.12 + 2.5 * max(0.0, 0.52 + 0.69 * grain + 0.34 * rough) ** 2
            for lamp in lights:
                a, b, z = lamp[0] - x, lamp[1] - y, max(0.14, lamp[2])
                rr = a * a + b * b + z * z
                if rr > 185:
                    continue
                diff = z / (0.39 + rr) ** 1.3
                offset = (dy * a - dx * b) + rough * 0.063
                along = (dx * a + dy * b) + z * (dx * dx + dy * dy) / dz
                spec = exp(
                    -(offset**2) / (0.012 + 0.012 * rr) - along**2 / (0.25 + 1.35 * rr)
                )
                falloff = (1 - rr / 185) ** 2
                k = (
                    haze
                    * falloff
                    * (
                        0.17 * diff * max(0.12, 1 + 0.4 * grain + 0.17 * rough)
                        + 0.43 * spec * glint / (1 + 0.16 * rr)
                    )
                )
                for ch in range(3):
                    buf[j, i, ch] += k * lamp[3 + ch]
    return buf


@njit(cache=True, parallel=True)
def composite_ground(sky, ground):
    for j in prange(sky.shape[0]):
        for i in range(sky.shape[1]):
            if ground[j, i, 0] > 0:
                for c in range(3):
                    sky[j, i, c] = ground[j, i, c]


class Valley:
    def __init__(self):
        rng = np.random.default_rng(123)
        self.stars = rng.uniform([-470, 220, 0], [470, 320, 270], (3900, 3))
        self.colors = rng.random((len(self.stars), 1)) ** 5 * 0.68 * (0.62, 0.78, 1)
        self.ridge = []
        x = np.linspace(-900, 900, 4801)
        for i in range(3):
            z = sum(
                cv.resize(
                    rng.normal(size=(1, k)), (len(x), 1), interpolation=cv.INTER_CUBIC
                )[0]
                * a
                for k, a in [(44, 5.3), (146, 2.1), (550, 0.55), (4500, 0.22)]
            )
            self.ridge.append(
                np.column_stack(
                    (x, np.full_like(x, 335 - i * 56), np.maximum(0.1, z + 21 - i * 8))
                )
            )
        # Small clusters of lights give the eye a stable, distant scale cue.
        x = rng.uniform(-240, 240, (53, 1)) + rng.normal(size=(53, 18)) * 4.7
        self.town = np.column_stack(
            (
                x.ravel(),
                rng.uniform(165, 201, x.size),
                rng.exponential(0.67, x.size) + 0.12,
            )
        )
        self.lamps = rng.uniform(0.03, 1.7, (x.size, 1)) * rng.uniform(
            (0.58, 0.32, 0.12), (1.0, 0.72, 0.43), (x.size, 3)
        )

    def scene(self, t, cam, lights, buffers):
        _, axes, f = cam
        y, x = np.mgrid[:135, :240].astype("f")
        h = ((x - 120) * axes[0, 2] + (y - 67.5) * axes[1, 2]) * 8 / f + axes[2, 2]
        sky = np.array([0.00044, 0.00092, 0.0032], "f") + np.exp(-abs(h) * 6)[
            :, :, None
        ] * np.array([0.011, 0.018, 0.049], "f")
        sky = cv.resize(sky.astype("f"), (W, H), dst=buffers.sky)
        lamps = buffers.light
        lamps.fill(0)
        dots(lamps, *project(self.stars, cam), self.colors)
        for i, ridge in enumerate(self.ridge):
            xy, d = project(ridge, cam)
            xy = xy[d > 0.1]
            poly = (
                np.vstack([xy, [18000, 24000], [-18000, 24000]])
                .clip(-32000, 32000)
                .astype("i")
            )
            cv.fillPoly(
                sky, [poly], tuple(np.array([0.0049, 0.007, 0.018]) * (1 - i * 0.34))
            )
            cv.fillPoly(lamps, [poly], (0, 0, 0))
        dots(lamps, *project(self.town, cam), self.lamps)
        plane = floor(*cam, np.asarray(lights, dtype="f").reshape(-1, 7), NOISE, t)
        ground = cv.resize(plane, (W, H), dst=buffers.scratch)
        composite_ground(sky, ground)
        cv.add(sky, cv.GaussianBlur(lamps, (3, 3), 0.62, dst=buffers.scratch), sky)
        return sky
