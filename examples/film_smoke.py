"""World-space density, light transport and front-to-back integration for the film pass."""

from math import ceil, cos, exp, sqrt

import numpy as np
from numba import get_num_threads, njit, prange, set_num_threads

from openpyro import physics, smoke
from openpyro.simulation import stream
from openpyro.transport import wind_field

set_num_threads(min(6, get_num_threads()))

# Smooth, periodic, three-dimensional value noise. No frame-order-dependent state.
NOISE = np.pad(
    np.random.default_rng(9741).standard_normal((95, 95, 95)).astype("f"),
    1,
    mode="wrap",
)[1:, 1:, 1:].copy()
NX, NY, NZ = 288, 128, 144
S = 6
LEFT, FRONT = -24.0, -8.0
SLICES = 54
W, H = 480, 270


@njit(cache=True)
def sample(a, x, y, z):
    i, j, k = int(x), int(y), int(z)
    dx, dy, dz = x - i, y - j, z - k
    return (
        (a[j, k, i] * (1 - dx) + a[j, k, i + 1] * dx) * (1 - dz)
        + (a[j, k + 1, i] * (1 - dx) + a[j, k + 1, i + 1] * dx) * dz
    ) * (1 - dy) + (
        (a[j + 1, k, i] * (1 - dx) + a[j + 1, k, i + 1] * dx) * (1 - dz)
        + (a[j + 1, k + 1, i] * (1 - dx) + a[j + 1, k + 1, i + 1] * dx) * dz
    ) * dy


@njit(cache=True)
def wrap(x):
    # The advection coordinates are small. Subtracting an integer period
    # avoids floating remainder in each of the three noise dimensions.
    return min(94.99999999999999, x - 95.0 * np.floor(x / 95.0))


@njit(cache=True)
def noise(a, x, y, z):
    return sample(a, wrap(x), wrap(y), wrap(z))


def deposits(c, paths, up, lead, fps):
    """Release local volumes at different ages, including during the ascent."""
    rng = stream(c["seed"], 88122)
    size = c["size"]
    cx, cy, cz = c["x"], c["y"], c["z"]
    begin = (c["start"] - 1) / fps
    span = (c["duration"] - 1) / fps
    for i in range(10 if lead else 0):
        q = i / 10
        px, py, pz = up[round(q * 64)]
        yield (
            begin - (1 - q) * lead,
            px,
            py,
            pz,
            0.23 if i else 0.48,
            0.40 * (1 - 0.60 * q) if i else 0.96,
            0.12,
            0.17,
            0.22,
            *smoke.LIFT,
        )
    # Ground-hugging launch exhaust, spreading outward from the platform.
    for i in range(5):
        angle = 1.25664 * i + rng.uniform(-0.24, 0.24)
        yield (
            begin - lead + 0.014 * i,
            up[0][0],
            up[0][1],
            0.18,
            0.19,
            0.81,
            0.91 * np.cos(angle),
            0.78 * np.sin(angle),
            -0.19,
            0.0,
            0.105,
        )
    # Thin expanding shell with a hollow core and irregular lobes.
    for i in range(8 if lead else 0):
        angle = 2.39996 * i + rng.uniform(-0.45, 0.45)
        z = rng.uniform(-0.74, 0.78)
        r = np.sqrt(1 - z * z)
        x, y = r * np.cos(angle), r * np.sin(angle)
        yield (
            begin + i * 0.022,
            cx + x * 0.14,
            cy + y * 0.14,
            cz + z * 0.14,
            size * rng.uniform(0.095, 0.156),
            0.31,
            x * size * 0.42,
            y * size * 0.42,
            z * size * 0.29,
            *smoke.burst(c["seed"], i),
        )
    # Trace a few continuous filaments instead of disconnected puffs.
    for pts, life in paths[:: max(1, len(paths) // 18)][:5]:
        if c["kind"] not in ("Chrysanthemum", "Willow", "Palm", "Brocade Crown"):
            continue
        for j in range(5, int(58 * life), 3):
            xyz = np.array((cx, cy, cz)) + size * np.asarray(pts[j])
            drift = (np.asarray(pts[j]) - pts[j - 1]) * (size * 4 / span)
            yield (
                begin + span * j / 64,
                *xyz,
                size * 0.031,
                0.085 + 0.042 * np.sin(j + pts[5][0] * 13),
                *drift,
                0.018,
                0.11,
            )
    for pts, life in paths[:: max(1, len(paths) // 11)]:
        for knot in (8, 20, int(45 * life)) if life > 0.65 else (8, 20, 34):
            j = knot + rng.randint(-3, 3)
            if j / 64 >= life:
                break
            x, y, z = pts[j]
            yield (
                begin + j * span / 64,
                cx + size * x,
                cy + size * y,
                cz + size * z,
                0.085 * size,
                0.30,
                # Wind has already displaced the star. Deposit part of its
                # local momentum into the smoke at the point it passes.
                *(np.clip((pts[j] - pts[j - 2]) * size * 32 / span, -9.0, 9.0) * 0.115),
                *smoke.WAKE,
            )


@njit(cache=True, parallel=True)
def density(
    events, t, wind, drift, turb, remaining, strength, tex, offsets, front=FRONT
):
    rho = np.zeros((NY, NZ, NX), np.float32)
    for event, q in enumerate(events):
        age = t - q[0]
        if age <= q[9] or age > remaining:
            continue
        # Advect in a common flow field with vertical shear and buoyancy.
        travel = 1 - exp(
            -age * (6.8 if q[9] > 0.08 or q[8] < 0 and q[9] == 0 else 1.65)
        )
        x = q[1] + q[6] * travel + age * (drift * 0.62 + wind * (0.74 + 0.035 * q[3]))
        y = q[2] + q[7] * travel + 0.13 * age
        # Decaying heat drives buoyant rise and overturn at the blast front.
        rise = 1.15 if q[9] > 0.08 else 0.54
        z = max(
            0.07, q[3] + q[8] * travel + rise * (1 - exp(-0.71 * age)) + 0.087 * age
        )
        x += offsets[event, 0]
        y += offsets[event, 1]
        z += offsets[event, 2]
        if q[9] > 0.08:
            turn = 3.6 * age + q[8]
            roll = (1 - exp(-3 * age)) * exp(-0.56 * age) * turb
            x += q[6] * 0.21 * roll * np.sin(turn)
            y += q[7] * 0.21 * roll * np.sin(turn)
            z -= 0.42 * roll * np.cos(turn)
        r0 = q[4]
        phase = min(1.0, (age - q[9]) / q[10])
        formed = 0.5 - 0.5 * cos(3.14159265 * phase)
        # Let a thin wisp broaden before it reaches its full optical depth.
        radius_base = r0 + 0.24 * sqrt(age) + 0.087 * age
        r = radius_base * (0.54 + 0.46 * formed)
        mass = (
            q[5]
            * formed
            * (1 - age / remaining) ** 1.4
            * (r0 / radius_base) ** 1.91
            * strength
        )
        x, y, z = (x - LEFT) * S, (y - front) * S, z * S
        radius = 1.8 * r * S
        for j in range(max(0, int(y - radius)), min(NY, ceil(y + radius))):
            for k in range(max(0, int(z - radius)), min(NZ, ceil(z + radius))):
                d = radius * radius - (y - j) ** 2 - (z - k) ** 2
                if d <= 0:
                    continue
                w = sqrt(d)
                for i in range(max(0, int(x - w)), min(NX, ceil(x + w))):
                    s = (d - (i - x) ** 2) / (radius * radius)
                    hollow = 0.72 * age * exp(1 - age) * turb
                    rho[j, k, i] += (
                        mass * s * s * (1 + min(0.85, hollow) * (1.25 - 1.9 * s))
                    )
    for j in prange(NY):
        for k in range(NZ):
            for i in range(NX):
                if rho[j, k, i] < 0.00005:
                    continue
                x = i / S - t * (drift * 0.62 + wind * (0.74 + 0.035 * k / S))
                z = k / S - 0.27 * t
                y = (front - FRONT) + j / S - 0.13 * t
                w = noise(tex, x * 0.78, y * 0.73, z * 0.69 + t * 0.16)
                a = noise(
                    tex, x * 1.75 + w * turb, y * 0.5 - t * 0.11, z * 1.9 + 0.9 * w
                )
                b = noise(tex, x * 3.2, y * 1.2 + w, z * 3.5 + a)
                rho[j, k, i] *= min(
                    3.4, max(0.01, 0.46 + 1.18 * w + 1.05 * a + 0.66 * b)
                )
    return rho


@njit(cache=True, parallel=True)
def scattering_cells(rho):
    """Conservative occupancy for two density cells per lighting interval."""
    ny, nz, nx = rho.shape
    mask = np.zeros((ny // 2, nz // 2, nx // 2), np.bool_)
    # Assign one Y plane per worker. Three sample planes bound two cells.
    # Mark both neighboring cells when a nonzero sample sits on a boundary.
    for j in prange(ny // 2):
        for y in range(2 * j, min(2 * j + 3, ny)):
            for z in range(nz):
                k = z // 2
                for x in range(nx):
                    if rho[y, z, x] < 0.00039:
                        continue
                    i = x // 2
                    mask[j, k, i] = True
                    if x > 0 and x % 2 == 0:
                        mask[j, k, i - 1] = True
                    if z > 0 and z % 2 == 0:
                        mask[j, k - 1, i] = True
                        if x > 0 and x % 2 == 0:
                            mask[j, k - 1, i - 1] = True
    return mask


@njit(cache=True, parallel=True)
def integrate(
    rho, lighting, eye, axis, f, ambient, front=FRONT, flying=False, tex=None, t=0.0, mask=None
):
    red, green, blue = lighting
    # Trace to each light through the same extinction field, then integrate
    # single scattering along the view ray. Keep partial depth for spark occlusion.
    radiance = np.zeros((H, W, 3), np.float32)
    through = np.empty((SLICES + 1, H, W), np.float32)
    for v in prange(H):
        for u in range(W):
            sx = (u * 4 + 2 - 960) / f
            sy = (v * 4 + 2 - 540) / f
            dx = axis[2, 0] + axis[0, 0] * sx + axis[1, 0] * sy
            dy = axis[2, 1] + axis[0, 1] * sx + axis[1, 1] * sy
            dz = axis[2, 2] + axis[0, 2] * sx + axis[1, 2] * sy
            step = 0.39 * (sqrt(1 + sx * sx + sy * sy) if flying else 1 / dy)
            trans = 1.0
            through[0, v, u] = 1.0
            for h in range(SLICES):
                # With a banked camera even a forward-facing ray can be
                # parallel to world Y. Use camera depth for the flight pass.
                depth = (h + 0.5) * 0.39
                if not flying:
                    depth = (front + depth - eye[1]) / dy
                y = eye[1] + dy * depth
                x = eye[0] + dx * depth
                z = eye[2] + dz * depth
                gx, gy, gz = (x - LEFT) * S, (y - front) * S, z * S
                through[h + 1, v, u] = trans
                if depth <= 0 or not (
                    0 < gx < NX - 1 and 0 < gy < NY - 1 and 0 < gz < NZ - 1
                ):
                    continue
                if mask is not None and not mask[int(gy) >> 1, int(gz) >> 1, int(gx) >> 1]:
                    continue
                d = sample(rho, gx, gy, gz)
                if d < 0.0004:
                    continue
                if flying and tex is not None:
                    # Advected sub-voxel turbulence becomes visible inside
                    # the cloud, where each density cell covers many pixels.
                    q = noise(
                        tex,
                        4.5 * (x - 0.32 * t),
                        3.8 * (y - 0.13 * t),
                        5.2 * (z - 0.27 * t),
                    )
                    vorticity = noise(
                        tex,
                        9.3 * (x - 0.32 * t) + q,
                        8 * (y - 0.13 * t),
                        10.8 * (z - 0.27 * t) + q,
                    )
                    d *= max(0.06, min(2.8, 0.92 + 0.67 * q + 0.38 * vorticity))
                kx, ky, kz = gx * 0.5, gy * 0.5, gz * 0.5
                shade = 1 / (1 + 2.4 * d)
                r = sample(red, kx, ky, kz) + ambient * 0.64 * shade
                g = sample(green, kx, ky, kz) + ambient * 0.79 * shade
                b = sample(blue, kx, ky, kz) + ambient * shade
                a = 1 - exp(-d * step)
                radiance[v, u, 0] += trans * a * r
                radiance[v, u, 1] += trans * a * g
                radiance[v, u, 2] += trans * a * b
                trans *= 1 - a
                through[h + 1, v, u] = trans
    return radiance, through


@njit(cache=True, parallel=True)
def illuminate(rho, sources, eye, front=FRONT, mask=None):
    # Compute light transport at half the density resolution. A point light
    # only touches voxels in its support and empty space needs no shading.
    red = np.zeros((NY // 2 + 1, NZ // 2 + 1, NX // 2 + 1), np.float32)
    green = np.zeros_like(red)
    blue = np.zeros_like(red)
    for j in prange(NY // 2):
        for source in range(len(sources)):
            src = sources[source]
            dx = (src[0] - LEFT) * S
            dy = (src[1] - front) * S - j * 2.0
            dz = src[2] * S
            reach = src[6] * S * S - dy * dy
            if reach <= 0:
                continue
            r = sqrt(reach)
            for k in range(
                max(0, int((dz - r) * 0.5)), min(NZ // 2, ceil((dz + r) * 0.5))
            ):
                oz = dz - k * 2.0
                if reach <= oz * oz:
                    continue
                w = sqrt(reach - oz * oz)
                for i in range(
                    max(0, int((dx - w) * 0.5)), min(NX // 2, ceil((dx + w) * 0.5))
                ):
                    if mask is not None and not mask[j, k, i]:
                        continue
                    ox = dx - i * 2.0
                    dd = (ox * ox + dy * dy + oz * oz) / (S * S)
                    if dd >= src[6]:
                        continue
                    tau = 0.0
                    for frac in (0.125, 0.375, 0.625, 0.875):
                        xx, yy, zz = (
                            i * 2 + ox * frac,
                            j * 2 + dy * frac,
                            k * 2 + oz * frac,
                        )
                        if 0 < xx < NX - 1 and 0 < yy < NY - 1 and 0 < zz < NZ - 1:
                            tau += rho[int(yy), int(zz), int(xx)]
                    weight = (
                        exp(-tau * sqrt(dd) * 0.24)
                        * (1 - dd / src[6]) ** 2
                        / (1.45 + dd)
                    )
                    # Henyey-Greenstein phase, relative to isotropic scattering.
                    vx = LEFT + i * 2 / S - eye[0]
                    vy = front + j * 2 / S - eye[1]
                    vz = k * 2 / S - eye[2]
                    cosine = (ox * vx + dy * vy + oz * vz) / (
                        S * sqrt(dd * (vx * vx + vy * vy + vz * vz) + 1e-8)
                    )
                    g = 0.31
                    weight *= (1 - g * g) / (1 + g * g - 2 * g * cosine) ** 1.5
                    red[j, k, i] += src[3] * weight
                    green[j, k, i] += src[4] * weight
                    blue[j, k, i] += src[5] * weight
    return red, green, blue


def roll(events, t, p):
    """Two midpoint steps from each release, reconstructed on arbitrary seeks."""
    age = np.clip(
        t - events[:, 0], 0, p["afterglow"] / physics.options()["dissipation"]
    )
    dt = age * 0.5
    initial = events[:, 1:4]
    speed = np.zeros_like(initial)
    speed[:, 0] = p["smoke_drift"] * 0.62 + p["wind"] * (0.74 + 0.035 * initial[:, 2])
    speed[:, 1:] = (0.13, 0.27)
    rate = np.where(
        (events[:, 9] > 0.08) | ((events[:, 8] < 0) & (events[:, 9] == 0)), 6.8, 1.65
    )

    def eddy(point, age):
        v = wind_field(point, events[:, 0] + age, p["wind"], p["turbulence"])
        v[:, 0] -= p["wind"] * (0.74 + 0.035 * initial[:, 2])
        v[:, 1] -= 0.13
        return v

    delta = np.zeros_like(initial)
    for h in (0.0, 1.0):

        def position(a):
            return (
                initial
                + speed * a[:, None]
                + events[:, 6:9] * (1 - np.exp(-a * rate))[:, None]
            )

        a = h * dt
        v = eddy(position(a) + delta, a)
        mid = a + 0.5 * dt
        x = position(mid) + delta + v * (0.5 * dt[:, None])
        delta += eddy(x, mid) * dt[:, None]
    delta[:, 2] += 0.22 * (1 - np.exp(-1.75 * age)) - 0.045 * age
    return delta


def lighting_nodes(mask):
    """A scattering cell needs the eight light samples at its corners."""
    nodes = mask.copy()
    nodes[1:] |= mask[:-1]
    nodes[:, 1:] |= nodes[:, :-1]
    nodes[:, :, 1:] |= nodes[:, :, :-1]
    return nodes


def medium(events, t, lights, cam, p, *, flying=False):
    if not p["smoke"] or not p["smoke_density"] or not len(events):
        return np.zeros((H, W, 3), "f"), np.ones((SLICES + 1, H, W), "f")
    # Translate by whole lighting cells so stationary clouds keep their shape.
    front = np.floor((cam[0][1] - 0.5) * S / 2) * 2 / S if flying else FRONT
    if flying:
        live = (events[:, 0] <= t) & (
            events[:, 0] >= t - p["afterglow"] / physics.options()["dissipation"]
        )
        events = events[live & (events[:, 2] > front - 9)]
    events = events.copy()
    events[:, 4] *= physics.options()["diffusion"] ** 0.5
    grid = density(
        events,
        t,
        p["wind"],
        p["smoke_drift"],
        p["turbulence"],
        p["afterglow"] / physics.options()["dissipation"],
        p["smoke_density"] * (0.69 + 0.27 * p["humidity"]),
        NOISE,
        roll(events, t, p),
        front,
    )
    mask = scattering_cells(grid)
    if not mask.any():
        return np.zeros((H, W, 3), "f"), np.ones((SLICES + 1, H, W), "f")
    lighting = illuminate(
        grid, np.array(lights, dtype="f").reshape(-1, 7), cam[0], front, lighting_nodes(mask)
    )
    ambient = 0.059 + 0.09 * p["sky_glow"]
    return integrate(
        grid, lighting, *cam, ambient * (0.19 if flying else 1), front, flying, NOISE, t, mask
    )
