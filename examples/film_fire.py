"""Local ray-marched emission, absorption and refraction for stage jets."""

from math import exp, floor, sin, sqrt

import numpy as np
from numba import njit, prange

from examples.film import H, W, segment
from examples.film_smoke import NOISE, noise, sample
from openpyro.combustion import jet


@njit(cache=True)
def smooth_coord(p):
    i = floor(p)
    u = p - i
    return min(94.999999, i % 95 + u * u * (3 - 2 * u))


@njit(cache=True)
def eddies(tex, x, y, z):
    # Rotate the lattice off the ray axes to suppress parallel shelves.
    return sample(
        tex,
        smooth_coord(0.8 * x + 0.6 * z),
        smooth_coord(y),
        smooth_coord(0.8 * z - 0.6 * x),
    )


@njit(cache=True)
def field(tex, x, y, h, t, seed, front, base, column):
    # Material rises through an accelerating core. Domain warp the coarser
    # octaves before sampling detail so the flame edge folds in on itself.
    z = 5.4 * h - t * 7.8 + seed
    a = eddies(tex, x * 1.12 + seed, y * 1.17, z)
    b = eddies(tex, y * 1.34 - seed, z + 0.35 * a, x * 1.06)
    bend = 0.027 + 0.34 * h
    x += bend * (a + 0.5 * sin(2.4 * z + seed))
    y += bend * (b + 0.45 * sin(1.7 * z))
    r = sqrt(x * x + y * y)
    spread = (1 - exp(-h * 8)) * (1 - 0.72 * h)
    radius = (0.135 + 0.79 * spread) * (0.77 if column else 1)
    radius *= 1 + 0.20 * exp(-(((h - front + 0.12) / 0.18) ** 2))
    if r > radius + 0.68:
        return 0.0, 0.0
    v = z + 0.32 * a + 0.19 * b
    roll = eddies(tex, x * 3.75 + 0.6 * b, y * 3.12 + seed, 2.3 * v)
    tear = eddies(tex, x * 8.2 + a, y * 7.7 + 0.55 * roll, v * 4.9 + 0.62 * roll)
    fine = eddies(tex, x * 17 + roll, y * 17 + b, v * 10 + tear)
    eddy = 0.45 * a + 0.30 * roll + 0.18 * tear + 0.07 * fine
    # The same eddies deform the rising front and break up the dying base.
    cap = (front - h) * 5.3 + eddy * 1.35 + 0.32 * b
    root = (h - base) * 6.4 + eddy if base > 0 else 1.0
    body = (radius - r) / (0.13 + 0.30 * h) + eddy * 1.04 + 0.28 * tear + 0.13 * fine
    fill = min(1.0, cap, root, body, 4 * (radius + 0.68 - r))
    if fill <= 0:
        return 0.0, 0.0
    heat = 0.45 + 0.43 * fill - 0.50 * h + 0.24 * roll + 0.19 * tear + 0.23 * eddy
    heat += 0.18 * exp(-r * 5.0)
    return fill, max(0.0, min(1.0, heat))


@njit(cache=True, parallel=True)
def volume(
    buf, emission, eye, axes, f, center, size, width, t, seed, state, column, tex, trans
):
    front, base, fuel, flash = state
    # Clip rays to a finite volume in local units. Leave a thin region of
    # refracting air after the fuel stops, without touching unrelated pixels.
    ex, ey, ez = eye[0] - center[0], eye[1] - center[1], eye[2] - center[2]
    extent = width * 1.65
    for j in prange(H):
        sy = (j + 0.5 - H / 2) / f
        for i in range(W):
            sx = (i + 0.5 - W / 2) / f
            dx = axes[2, 0] + axes[0, 0] * sx + axes[1, 0] * sy
            dy = axes[2, 1] + axes[0, 1] * sx + axes[1, 1] * sy
            dz = axes[2, 2] + axes[0, 2] * sx + axes[1, 2] * sy
            lo, hi = 0.065, 32.0
            for origin, direction, low, high in (
                (ex, dx, -extent, extent),
                (ey, dy, -extent, extent),
                (ez, dz, 0.0, 1.43 * size),
            ):
                inv = 1 / (direction + 1e-14)
                near, far = (low - origin) * inv, (high - origin) * inv
                lo, hi = max(lo, min(near, far)), min(hi, max(near, far))
            if hi <= lo:
                continue
            mid = 0.5 * (lo + hi)
            x, y, h = (
                (ex + mid * dx) / width,
                (ey + mid * dy) / width,
                (ez + mid * dz) / size,
            )
            if h > 0.08 and h < 1.4:
                grad = exp(-1.8 * (x * x + y * y)) * min(
                    1, h * 2, (1.4 - h) * 2.8, (t + 0.06) * 6, (1.29 - t) * 4
                )
                amount = grad * min(5.0, 32 / mid)
                u = int(i + 0.5 + amount * noise(tex, x * 6, seed, h * 23 - 19 * t))
                v = int(j + 0.5 + amount * noise(tex, seed, x * 4, h * 16 - 15 * t))
                if 0 <= u < W and 0 <= v < H:
                    for k in range(3):
                        emission[j, i, k] += buf[v, u, k] - buf[j, i, k]
            if fuel <= 0 or base > front + 0.36:
                continue
            step = 0.030 * width
            # A fixed subpixel sequence breaks up the ray march bands.
            d = lo + step * ((0.75487767 * i + 0.56984029 * j) % 1)
            red, green, blue, through = 0.0, 0.0, 0.0, 1.0
            while d < hi and through > 0.005:
                h = (ez + d * dz) / size
                if h < front + 0.28 and h > base - 0.25:
                    x, y = (ex + d * dx) / width, (ey + d * dy) / width
                    fill, heat = field(tex, x, y, h, t, seed, front, base, column)
                    if fill > 0:
                        opacity = 1 - exp(-0.175 * fill * fuel)
                        # Scene-linear radiance. Hot islands drive yellow and
                        # white shoulders, cooler sheets stay thin and red.
                        power = through * opacity * (0.38 + 17 * heat**3.2 + 7 * flash)
                        red += power
                        green += power * (0.015 + 0.49 * heat**3.4)
                        blue += power * (0.001 + 0.26 * heat**11)
                        through *= 1 - opacity
                d += step
            attenuation = sample(
                trans,
                min(478.99, i * 0.25),
                min(53.99, mid / 0.39),
                min(268.99, j * 0.25),
            )
            emission[j, i, 0] += red * attenuation
            emission[j, i, 1] += green * attenuation
            emission[j, i, 2] += blue * attenuation


class Torch:
    def __init__(self, c, fps):
        self.cue = c
        self.start = (c["start"] - 1) / fps
        self.span = c["duration"] / fps
        self.center = np.array([c[k] for k in "xyz"])
        rng = np.random.default_rng(c["seed"])
        self.grains = rng.uniform(0, 1, (245, 7))
        self.events = []
        for i in range(22):
            a = i / 22
            x, y = rng.normal(0, 0.21, 2)
            self.events.append(
                (
                    self.start + a * self.span,
                    *(self.center + (x, y, 0.18 + a * c["size"] * 0.61)),
                    0.28 + 0.18 * a,
                    0.69,
                    x,
                    y,
                    0.59 + a * 0.31,
                    0.018,
                    0.32,
                )
            )

    def state(self, t):
        return jet(self.cue["kind"], self.cue["seed"], (t - self.start) / self.span)

    def lights(self, t):
        front, base, fuel, flash = self.state(t)
        if fuel <= 0:
            return []
        power = max(0, front - base) ** 0.62 * fuel
        c = self.cue
        return [
            (
                *(self.center + (0, 0, c["size"] * (base + (front - base) * h))),
                k,
                0.285 * k,
                0.037 * k,
                135.0,
            )
            for h, k in ((0.19, 1.65 * power + 4.5 * flash), (0.63, 1.85 * power))
        ]

    def draw(self, buf, emission, cam, prev, t, shutter, trans, project):
        c = self.cue
        u = (t - self.start) / self.span
        if not 0 <= u < 1.29:
            return
        volume(
            buf,
            emission,
            *cam,
            self.center,
            c["size"],
            c["width"],
            u,
            c["seed"] * 0.731,
            tuple(self.state(t)),
            c["kind"] == "Flame Column",
            NOISE,
            trans,
        )
        # Hot grains separate near the rolling shoulders and cool in flight.
        release, life, angle, speed, height, strength, spread = self.grains.T
        age = u - (0.09 + release * 0.72)
        burn = age / (0.10 + 0.40 * life)
        active = (burn > 0) & (burn < 1)

        def position(dt):
            radius = (0.10 + 0.38 * height + dt * (0.7 + 2.1 * spread)) * c["width"]
            return (
                self.center
                + np.column_stack(
                    (
                        radius * np.cos(angle * 6.283) + dt * 0.42,
                        radius * np.sin(angle * 6.283),
                        c["size"]
                        * (
                            0.06
                            + height * 0.53 * np.minimum(1, release * 6)
                            + (1.8 * speed + 0.43) * dt
                            - dt**2
                        ),
                    )
                )[active]
            )

        xy, depth = project(position(age), cam)
        old, old_depth = project(
            position(np.maximum(0, age - shutter / self.span)), prev
        )
        for i, gain in enumerate((strength**2 * (1 - burn) ** 2)[active]):
            if min(depth[i], old_depth[i]) > 0.15:
                segment(
                    emission,
                    *old[i],
                    *xy[i],
                    1.0,
                    0.18 + 0.35 * gain,
                    0.026,
                    100 * gain,
                    1.1,
                )
