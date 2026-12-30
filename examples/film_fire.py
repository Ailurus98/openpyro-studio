"""Local ray-marched emission, absorption and refraction for stage jets."""

from math import exp, floor, sqrt

import numpy as np
from numba import njit, prange

from examples.film import H, W, segment
from examples.film_smoke import NOISE, noise, sample
from openpyro import combustion, physics
from openpyro.combustion import jet, parcel

gas = njit(cache=True)(parcel)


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
def field(tex, x, y, h, t, seed, front, base, settings, z, radius, shear):
    # Material rises through an accelerating core. Domain warp the coarser
    # octaves before sampling detail so the flame edge folds in on itself.
    buoyancy, cooling, breakup, _, gust = settings
    a = eddies(tex, x * 1.12 + seed, y * 1.17, z)
    b = eddies(tex, y * 1.34 - seed, z + 0.35 * a, x * 1.06)
    bend = (0.025 + 0.23 * h) * gust
    # Evolve two transverse shears independently instead of winding the
    # entire plume along a periodic helix.
    x += bend * (a + 0.53 * shear)
    y += bend * (b + 0.49 * eddies(tex, z * 1.41, x * 2.9 - t, seed + 19))
    r = sqrt(x * x + y * y)
    if r > radius + 0.68:
        return 0.0, 0.0
    v = z + 0.32 * a + 0.19 * b
    roll = eddies(tex, x * 3.75 + 0.6 * b, y * 3.12 + seed, 2.3 * v + 2.7 * t)
    tear = eddies(
        tex, x * 8.2 + a - 3.1 * t, y * 7.7 + 0.55 * roll, v * 4.9 + 0.62 * roll
    )
    fine = eddies(tex, x * 17 + roll, y * 17 + b, v * 10 + tear + 8.1 * t)
    eddy = 0.45 * a + 0.30 * roll + 0.18 * tear + 0.07 * fine
    # The same eddies deform the rising front and break up the dying base.
    cap = (front - h) * 5.3 + eddy * 1.35 + 0.32 * b
    root = (h - base) * 6.4 + eddy if base > 0 else 1.0
    body = (radius - r) / (0.13 + 0.30 * h) + eddy * 1.04 + 0.28 * tear + 0.13 * fine
    _velocity, age, _progress, _remaining, burn, heat, _soot = gas(
        h, t, r / radius, roll, tear, fine, eddy, buoyancy, cooling, breakup
    )
    # Advect successive inlet pulses at local characteristic speed.
    inlet = eddies(tex, seed + 2 * x, 2 * y, (t - age) * 16)
    body += breakup * (0.38 * tear + 0.21 * fine + 0.32 * inlet - 0.35 * h)
    # Inlet packets detach along different streamlines after cutoff.
    root += 0.45 * inlet + breakup * (0.31 * roll + 0.19 * fine)
    body -= breakup * max(0.0, 0.36 - abs(inlet + 0.44 * roll)) * (0.6 + h)
    # Entrained air cuts through the core. A pocket is carried up with
    # its inlet packet and splits as the shear grows.
    pocket = 0.58 + 0.65 * inlet + 0.54 * tear - 0.49 * roll + 0.28 * fine
    fill = min(
        1.0,
        cap,
        root,
        body,
        4 * (radius + 0.68 - r),
        1 + breakup * (pocket - 0.74 + 0.4 * exp(-6 * h)),
    )
    if fill <= 0:
        return 0.0, 0.0
    return fill * burn * min(
        1.0, max(0.0, 0.66 + 0.42 * tear + 0.29 * inlet - 0.16 * r / radius)
    ), heat


@njit(cache=True, parallel=True)
def grid(tex, t, seed, front, base, column, settings, n):
    # Sample once per voxel instead of evaluating the field per pixel per step.
    data = np.zeros((2, n + 1, 2 * n + 1, n + 1), np.float32)
    buoyancy, _, _, scale, _ = settings
    heights = np.empty((2 * n, 2))
    for k in range(1, 2 * n):
        h = 1.43 * k / (2 * n)
        speed = 2.3 * exp(-1.9 * h) + buoyancy * 0.83 * (1 - exp(-2.6 * h))
        heights[k, 0] = (h * (4.1 + 1.68 * h) - t * (6.4 + 0.81 * speed)) * scale + seed
        spread = (1 - exp(-h * 8)) * (1 - 0.72 * h)
        radius = max(0.045, (0.135 + 0.79 * spread) * (0.77 if column else 1))
        radius *= 1 + 0.20 * exp(-(((h - front + 0.12) / 0.18) ** 2))
        heights[k, 1] = radius
    for j in prange(1, n):
        y = 3.3 * (j / n - 0.5)
        for k in range(1, 2 * n):
            h = 1.43 * k / (2 * n)
            if h > front + 0.28 or h < base - 0.25:
                continue
            z, radius = heights[k, 0], heights[k, 1]
            shear = eddies(tex, y * 2.8 + t, z * 1.7, seed)
            for i in range(1, n):
                x = 3.3 * (i / n - 0.5)
                if x * x + y * y > (1.36 + 0.24 * h) ** 2:
                    continue
                rho, heat = field(tex, x, y, h, t, seed, front, base, settings, z, radius, shear)
                data[0, j, k, i] = rho
                data[1, j, k, i] = heat * rho
    return data


@njit(cache=True, parallel=True)
def occupied_cells(density):
    """Mark 4³ blocks of cells touched by any nonzero interpolation corner."""
    ny, nz, nx = density.shape
    active = np.empty(((ny + 2) // 4, (nz + 2) // 4, (nx + 2) // 4), np.bool_)
    for j in prange(active.shape[0]):
        for k in range(active.shape[1]):
            for i in range(active.shape[2]):
                # Adjacent blocks share one sample plane, including at
                # resolutions that end in a partial block.
                hit = False
                for y in range(4 * j, min(4 * j + 5, ny)):
                    for z in range(4 * k, min(4 * k + 5, nz)):
                        for x in range(4 * i, min(4 * i + 5, nx)):
                            if density[y, z, x] != 0:
                                hit = True
                                break
                        if hit:
                            break
                    if hit:
                        break
                active[j, k, i] = hit
    return active


@njit(cache=True, parallel=True)
def volume(
    buf,
    emission,
    eye,
    axes,
    f,
    center,
    size,
    width,
    t,
    seed,
    state,
    column,
    tex,
    trans,
    data,
):
    front, base, fuel, flash = state
    # Clip rays to a finite volume in local units. Leave a thin region of
    # refracting air after the fuel stops, without touching unrelated pixels.
    ex, ey, ez = eye[0] - center[0], eye[1] - center[1], eye[2] - center[2]
    extent = width * 1.65
    density, thermal = data[0], data[1]
    occupied = occupied_cells(density)
    n = data.shape[1] - 1
    max_noise = max(abs(tex.min()), abs(tex.max()))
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
                # A displacement below half a pixel always samples itself.
                if abs(amount) * max_noise >= 0.499999:
                    u = int(i + 0.5 + amount * noise(tex, x * 6, seed, h * 23 - 19 * t))
                    v = int(j + 0.5 + amount * noise(tex, seed, x * 4, h * 16 - 15 * t))
                    if 0 <= u < W and 0 <= v < H:
                        for k in range(3):
                            emission[j, i, k] += buf[v, u, k] - buf[j, i, k]
            if fuel <= 0 or base > front + 0.36:
                continue
            step = 0.030 * width
            # A fixed subpixel sequence breaks up the ray march bands.
            jitter = 0.75487767 * i + 0.56984029 * j
            d = lo + step * (jitter - floor(jitter))
            red, green, blue, through = 0.0, 0.0, 0.0, 1.0
            while d < hi and through > 0.005:
                h = (ez + d * dz) / size
                if h < front + 0.28 and h > base - 0.25:
                    x, y = (ex + d * dx) / width, (ey + d * dy) / width
                    a, b, c = n * (0.5 + x / 3.3), n * (0.5 + y / 3.3), 2 * n * h / 1.43
                    if not (0 <= a < n and 0 <= b < n and 0 <= c < 2 * n):
                        d += step
                        continue
                    # Keep the same depth steps and jitter on empty rays.
                    if not occupied[int(b) >> 2, int(c) >> 2, int(a) >> 2]:
                        d += step
                        continue
                    fill = sample(density, a, b, c)
                    if fill > 0:
                        heat = sample(thermal, a, b, c) / fill
                        opacity = 1 - exp(-0.175 * fill * fuel)
                        # Scene-linear radiance. Hot islands drive yellow and
                        # white shoulders, cooler sheets stay thin and red.
                        power = through * opacity * (0.38 + 17 * heat**3.2 + 7 * flash)
                        red += power
                        green += power * (0.015 + 0.49 * heat**3.4)
                        blue += power * (0.001 + 0.26 * heat**11)
                        through *= 1 - opacity
                d += step
            if red == 0:
                continue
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
    def __init__(self, c, fps, wind=0.0, turbulence=0.65, density=1):
        cfg = physics.options(c["kind"])
        self.settings = tuple(
            float(cfg[k])
            for k in ("buoyancy", "cooling", "breakup", "scale", "jet_turbulence")
        )
        self.n = cfg["resolution"]
        self.cue = c
        self.start = (c["start"] - 1) / fps
        self.span = c["duration"] / fps
        self.center = np.array([c[k] for k in "xyz"])
        count = round(245 * density * cfg["fragmentation"])
        self.grains = combustion.jet_cache(c, fps, wind, turbulence, count)
        self.events = [
            (
                self.start + a * self.span,
                *(self.center + (x * c["width"], y * c["width"], h * c["size"])),
                0.28 + 0.18 * a,
                soot,
                x,
                y,
                0.46 * v,
                0.018,
                0.32,
            )
            for a, x, y, h, v, soot in combustion.exhaust(c, fps, 22)
        ]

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
        state = self.state(t)
        front, base, fuel, _ = state
        data = (
            grid(
                NOISE,
                u,
                c["seed"] * 0.731,
                front,
                base,
                c["kind"] == "Flame Column",
                self.settings,
                self.n,
            )
            if fuel > 0 and base <= front + 0.36
            else np.zeros((2, 2, 2, 2), "f")
        )
        volume(
            buf,
            emission,
            *cam,
            self.center,
            c["size"],
            c["width"],
            u,
            c["seed"] * 0.731,
            tuple(state),
            c["kind"] == "Flame Column",
            NOISE,
            trans,
            data,
        )
        # Hot grains separate near the rolling shoulders and cool in flight.
        tracks, release, life, strength = self.grains
        age = u - release
        burn = age / life
        active = (burn > 0) & (burn < 1) & (u < 1)
        if not active.any():
            return

        def position(dt):
            at = max(0, u - dt) * 64
            i = min(63, int(at))
            local = tracks[active, i] + (at - i) * (
                tracks[active, i + 1] - tracks[active, i]
            )
            return self.center + local * [c["width"], c["width"], c["size"]]

        xy, depth = project(position(0), cam)
        old, old_depth = project(position(shutter / self.span), prev)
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
