"""Depth-aware CPU film pass for the Waterfront demo. Linear HDR until final exposure."""

import math
import subprocess
import threading

import cv2 as cv
import numpy as np
from numba import njit, prange

from examples import film_city as city
from examples import film_smoke as smoke
from examples.film_city import H, W
from openpyro import embers, simulation

cv.setNumThreads(3)


def rgb(hex_string):
    return (
        np.array([int(hex_string[i : i + 2], 16) / 255 for i in (1, 3, 5)], "f") ** 2.2
    )


class Burst:
    def __init__(self, c, p, *, lift_from=None):
        self.kind = c["kind"]
        self.start = (c["start"] - 1) / p["fps"]
        self.duration = (c["duration"] - 1) / p["fps"]
        self.size = c["size"]
        self.center = np.array([c[k] for k in "xyz"])
        self.ca = rgb(c["color"])
        self.cb = rgb(c["end_color"])
        profile = simulation.PROFILES.get(self.kind)
        self.warm = profile.warmth if profile else 0.15
        self.detail = p["ember_density"] if p["view_mode"] == "Photographic" else 0.0
        paths, self.fragments = embers.trails(
            c, p["irregularity"], p["turbulence"], self.detail, p["wind"], p["fps"]
        )
        if self.fragments is not None:
            dust = self.fragments
            dust.points[:] = dust.points * self.size + self.center
        self.xyz = np.array([s.points for s in paths], "f")
        self.events = []
        self.samples = np.array(
            [np.column_stack((s.energy, s.heat)) for s in paths], "f"
        )
        self.params = np.array([[s.width, s.tail, s.life, s.birth] for s in paths], "f")
        self.up, self.lead = simulation.ascent(self.center, c["seed"], lift_from)
        main = [(pts, s.life) for pts, s in zip(self.xyz, paths) if s.birth == 0]
        self.events = list(smoke.deposits(c, main, self.up, self.lead, p["fps"]))
        self.xyz = self.xyz * self.size + self.center
        self.up = np.asarray(self.up)


@njit(cache=True)
def splat(img, x, y, r, g, b):
    if not (1 <= x < W - 2 and 1 <= y < H - 2):
        return
    ix, iy = int(x), int(y)
    for a in range(2):
        for j in range(2):
            w = (1 - abs(x - ix - a)) * (1 - abs(y - iy - j))
            img[iy + j, ix + a, 0] += w * r
            img[iy + j, ix + a, 1] += w * g
            img[iy + j, ix + a, 2] += w * b


@njit(cache=True)
def pixel(x, y, z, eye, axes, f):
    a = x - eye[0]
    b = y - eye[1]
    c = z - eye[2]
    d = axes[2, 0] * a + axes[2, 1] * b + axes[2, 2] * c
    if d <= 0.2:
        return -5000.0, -5000.0, 0.2
    return (
        960 + f * (axes[0, 0] * a + axes[0, 1] * b) / d,
        540 + f * (axes[1, 0] * a + axes[1, 1] * b + axes[1, 2] * c) / d,
        d,
    )


@njit(cache=True)
def segment(img, x, y, xx, yy, r, g, b, energy, width):
    dx = xx - x
    dy = yy - y
    distance = math.sqrt(dx * dx + dy * dy)
    # Clip long near-camera segments before integrating at subpixel spacing.
    lo, hi = 0.0, 1.0
    for origin, delta, extent in ((x, dx, W), (y, dy, H)):
        if abs(delta) < 1.0e-8:
            if origin < 0 or origin > extent:
                return
            continue
        left, right = -origin / delta, (extent - origin) / delta
        lo = max(lo, min(left, right))
        hi = min(hi, max(left, right))
    if hi <= lo:
        return
    steps = 1 + int(distance * (hi - lo) * 1.8)
    w = energy * (hi - lo) / steps
    for j in range(steps):
        t = lo + (hi - lo) * (j + 0.5) / steps
        a, b0 = x + t * dx, y + t * dy
        splat(img, a, b0, r * w, g * w, b * w)
        if width > 0.82 and distance > 0.0001:
            side = 0.31 * (width - 0.8)
            for sign in (-0.68, 0.68):
                splat(
                    img,
                    a + sign * dy / distance,
                    b0 - sign * dx / distance,
                    r * w * side,
                    g * w * side,
                    b * w * side,
                )


@njit(cache=True)
def visible(trans, x, y, depth_y):
    if not (0 <= x < 1916 and 0 <= y < 1076):
        return 1.0
    return smoke.sample(
        trans, x * 0.25, min(53.99, max(0.0, (depth_y - smoke.FRONT) / 0.39)), y * 0.25
    )


@njit(cache=True)
def incandescent(temperature):
    # Three wavelength bands of Planck radiance, white-balanced at 6000 K.
    red = math.expm1(23586.0 / temperature)
    return (
        1.0,
        1.556 * red / math.expm1(26399.0 / temperature),
        3.595 * red / math.expm1(31278.0 / temperature),
    )


@njit(cache=True)
def position(points, k, w):
    a, b, c, d = points[max(0, k - 1)], points[k], points[k + 1], points[min(64, k + 2)]
    return b + 0.5 * w * (
        c - a + w * (2 * a - 5 * b + 4 * c - d + w * (3 * (b - c) + d - a))
    )


@njit(cache=True)
def draw(
    img,
    tracks,
    samples,
    params,
    cam,
    t,
    ca,
    cb,
    warm,
    trans,
    shutter,
    previous,
    detail,
    atlas,
):
    eye, axes, f = cam
    for i in range(len(tracks)):
        width, tail, life, birth = params[i]
        if t <= birth or t > life + tail:
            continue
        # Integrate the moving head over the shutter. Older samples cool in place.
        a = max(birth, t - tail)
        b = min(t, life)
        x0 = y0 = dx0 = dy0 = 0.0
        start = int(a * 128)
        end = min(128, int(b * 128) + 1)
        d0 = 0.0
        last = a
        for j in range(start, end + 1):
            q = max(a, min(b, j / 128))
            k = min(63, int(q * 64))
            w = q * 64 - k
            px, py, pz = position(tracks[i], k, w)
            x, y, d = pixel(px, py, pz, eye, axes, f)
            # Project the same trail point at both shutter poses. A static
            # residual trail sweeps an area when seen from a moving camera.
            old_x, old_y, old_d = pixel(px, py, pz, *previous)
            dx, dy = old_x - x, old_y - y
            gain = samples[i, k, 0] * (1 - w) + samples[i, k + 1, 0] * w
            heat = samples[i, k, 1] * (1 - w) + samples[i, k + 1, 1] * w
            if j > start and q > last and gain > 0 and min(d, d0, old_d) > 0.34:
                u = (t - (q + last) * 0.5) / tail
                # Energy varies smoothly along a finite segment; no point train.
                intensity = (
                    gain * (1 - u) ** 1.7 * visible(trans, x, y, py) * (30 / d) ** 1.2
                )
                mix = heat * (0.38 + warm * 0.46)
                red = ca[0] + mix * (cb[0] - ca[0])
                green = ca[1] + mix * (cb[1] - ca[1])
                blue = ca[2] + mix * (cb[2] - ca[2])
                cooling = min(1.0, heat * 0.76 + u * 0.66)
                tr, tg, tb = incandescent(3650 - 2490 * cooling)
                ash = min(0.97, 0.04 + 0.26 * warm + 0.74 * cooling**2)
                red += (tr - red) * ash
                green += (tg - green) * ash
                blue += (tb - blue) * ash
                city.radiance(
                    atlas,
                    cam,
                    px,
                    py,
                    pz,
                    red,
                    green,
                    blue,
                    gain * (1 - u) ** 2 * (q - last) * (72 + 158 * warm),
                )
                intensity *= min(1.0, (1 - t) * 9)
                # The long tail is carried by independent grains. Only the
                # young, hot part still draws a connected streak.
                intensity *= 1 + detail * (1.72 * math.exp(-6 * t) - 0.56 + 0.19 * warm)
                # Many canopy trails share the same few pixels before the
                # heads spread out. Leave room for the point flash there.
                intensity *= 1 - warm * math.exp(-((q / 0.075) ** 2))
                intensity *= (max(d, 0.2) / 18) ** (0.52 * detail)
                length = math.hypot(x - x0, y - y0)
                travel = math.hypot(dx, dy)
                count = min(24, 1 + int(travel * 1.35))
                mass = (
                    intensity
                    * length
                    * (1.37 + 0.6 * warm)
                    / count
                    / (1 + 0.06 * travel**1.6)
                )
                # A point cannot glow before its own deposition.
                portion = min(1.0, max(0.0, (t - last) / max(1e-8, shutter)))
                for sub in range(count):
                    frac = (sub + 0.5) * portion / count
                    segment(
                        img,
                        x0 + dx0 * frac,
                        y0 + dy0 * frac,
                        x + dx * frac,
                        y + dy * frac,
                        red,
                        green,
                        blue,
                        mass * portion / (1 + 0.045 * travel),
                        width,
                    )
            x0, y0 = x, y
            d0 = min(d, old_d)
            dx0, dy0 = dx, dy
            last = q
        if t >= life or d <= 0.2:
            continue
        q = max(birth, t - shutter)
        k = min(63, int(64 * q))
        w = q * 64 - k
        x1, y1, z1 = position(tracks[i], k, w)
        x1, y1, d = pixel(x1, y1, z1, *previous)
        if d <= 0.2:
            continue
        power = gain * (30 / d) ** 2 * visible(trans, x, y, py) * min(1.0, (1 - t) * 12)
        white = 0.025 + 0.98 * math.exp(-t * 86)
        # Reduce clipped white heads in macro views, keep the shutter integral.
        power *= 1 + detail * (
            min(1.0, d / 22) ** 1.12 * (0.73 + 1.14 * math.exp(-t * 7)) - 1.0
        )
        mix = heat * detail
        if warm > 0.6:
            mix *= 0.85
        else:
            mix *= 0.36
        tr, tg, tb = incandescent(5300.0 - 3800.0 * heat)
        ash = 0.58 * heat**3
        r = (ca[0] + (cb[0] - ca[0]) * mix) * (1 - ash) + tr * (white + ash)
        g = (ca[1] + (cb[1] - ca[1]) * mix) * (1 - ash) + tg * (white + ash)
        blue = (ca[2] + (cb[2] - ca[2]) * mix) * (1 - ash) + tb * (white + ash)
        city.radiance(atlas, cam, px, py, pz, r, g, blue, gain * 2.8)
        segment(
            img,
            x1,
            y1,
            x,
            y,
            r,
            g,
            blue,
            power * 16,
            width * 1.14,
        )


@njit(cache=True)
def grains(
    img,
    points,
    energy,
    heat,
    release,
    duration,
    radius,
    cam,
    previous,
    t,
    ca,
    warm,
    trans,
    shutter,
    atlas,
):
    # Each grain persists across frames. Integrate both camera and particle
    # motion, clipping the shutter interval to the grain's own exposure.
    count = points.shape[1] - 1
    for i in range(len(release)):
        u = (t - release[i]) / duration[i]
        if u <= 0 or u >= 1:
            continue
        j = min(count - 1, int(u * count))
        w = u * count - j
        px, py, pz = points[i, j] * (1 - w) + points[i, j + 1] * w
        x, y, d = pixel(px, py, pz, *cam)
        if d < 0.34:
            continue
        a = max(0.0, u - shutter / duration[i])
        k = min(count - 1, int(a * count))
        f = a * count - k
        ax, ay, az = points[i, k] * (1 - f) + points[i, k + 1] * f
        sx, sy, sd = pixel(ax, ay, az, *previous)
        if sd < 0.34:
            continue
        gain = energy[i, j] * (1 - w) + energy[i, j + 1] * w
        h = heat[i, j] * (1 - w) + heat[i, j + 1] * w
        power = gain * 27 * (28 / max(1.0, d)) ** 1.52 * visible(trans, x, y, py)
        if shutter > 0:
            power *= min(1.0, (t - release[i]) / shutter)
        # Near-white hot specks cool through gold into a muted red.
        tint = 0.36 + 0.57 * warm
        r = ca[0] * (1 - tint) + tint
        g = ca[1] * (1 - tint) + tint * (1.29 - 1.02 * h)
        b = ca[2] * (1 - tint) + tint * (1.11 - h) ** 2
        city.radiance(atlas, cam, px, py, pz, r, g, b, gain * 2.0)
        segment(img, sx, sy, x, y, r, g, b, power, radius[i])


def ascent(img, cam, b, t, trans):
    q = 1 + t / b.lead
    end = q * 64
    p = b.up
    v = np.linspace(max(0, end - 10), end, 26)
    positions = np.stack(
        [np.interp(v, np.arange(65), p[:, j]) for j in range(3)], axis=1
    )
    xy = city.project(positions, cam)
    for j, (x, y) in enumerate(xy[1:], 1):
        a = j / 25
        osc = math.sin(2.73 * v[j] + b.center[0])
        energy = visible(trans, x, y, positions[j, 1]) * a**3 * (1 + 0.54 * osc)
        segment(
            img,
            *xy[j - 1],
            x,
            y,
            1.0,
            0.54,
            0.2,
            energy * (4 + math.dist(xy[j - 1], xy[j])),
            a,
        )
        if osc > 0.59:
            splat(
                img,
                x + 3 * math.sin(13 * v[j]),
                y + 3,
                energy * 3,
                energy,
                0.13 * energy,
            )
    splat(img, x, y, 19 * energy, 12 * energy, 5 * energy)
    return positions[-1]


class FrameBuffers(threading.local):
    """Private scratch per rendering thread. Only develop() results escape."""

    def __init__(self):
        self.sky = np.empty((H, W, 3), "f")
        self.light = np.empty_like(self.sky)
        self.scratch = np.empty_like(self.sky)
        self.gray = np.empty((H, W), "f")

    def composite(self, sky, through, haze):
        cv.resize(through[-1], (W, H), dst=self.gray)
        cv.resize(haze, (W, H), dst=self.scratch)
        _composite(sky, self.gray, self.scratch)

    def grain(self, seed):
        return np.random.default_rng(seed).standard_normal(dtype="f", out=self.gray)


@njit(cache=True, parallel=True)
def _composite(sky, transmission, haze):
    for j in prange(sky.shape[0]):
        for i in range(sky.shape[1]):
            for c in range(3):
                sky[j, i, c] = sky[j, i, c] * transmission[j, i] + haze[j, i, c]


@njit(cache=True, parallel=True)
def highlights(buf, dst=None):
    # Most pixels are below the optical knee. Avoid splitting a full HDR
    # frame into planes or evaluating the response for dark pixels.
    bright = np.empty_like(buf) if dst is None else dst
    for j in prange(buf.shape[0]):
        for i in range(buf.shape[1]):
            peak = max(buf[j, i, 0], buf[j, i, 1], buf[j, i, 2])
            gain = np.float32(0)
            if peak > np.float32(0.39):
                gain = (peak - np.float32(0.39)) / (peak + np.float32(0.01))
                gain /= (np.float32(1) + peak / np.float32(12)) ** np.float32(0.9)
            for c in range(3):
                bright[j, i, c] = buf[j, i, c] * gain
    return bright


def bloom(buf, amount, p, buffers=None):
    out = np.empty_like(buf) if buffers is None else buffers.light
    out.fill(0)
    if not amount:
        return out
    # The first downsample consumes the highlights before the same memory
    # becomes the resize destination for all five pyramid levels.
    scratch = np.empty_like(buf) if buffers is None else buffers.scratch
    bright = highlights(buf, scratch)
    photo = p["view_mode"] == "Photographic"
    for i, gain in enumerate((1.62, 0.96, 0.54, 0.29, 0.13)):
        bright = cv.pyrDown(bright)
        spread = cv.GaussianBlur(bright, (7, 7), 1.32)
        if photo and i == 2 and p["diffraction"]:
            spread += (
                p["diffraction"]
                * (cv.blur(bright, (21, 1)) + cv.blur(bright, (1, 15)))
                * 0.3
            )
        if photo and i >= 2:
            spread[:, :, 0] *= 1 + p["halation"]
        cv.resize(spread, buf.shape[1::-1], dst=scratch)
        cv.addWeighted(out, 1.0, scratch, gain * amount, 0, out)
    return out


@njit(cache=True)
def shoulder(value, knee):
    v = value / (1 + value / knee) ** 0.83
    if v <= 0.75:
        return v
    # Continuous slope at the join, with headroom for the ignition point.
    return 1 - 0.25 / (1 + 4 * (v - 0.75))


@njit(cache=True, parallel=True)
def develop(buf, exposure, latitude, saturation, grain, noise):
    result = np.empty(buf.shape, np.uint8)
    knee = 2.0 ** (latitude * 0.35 - 1.75)
    height, width = buf.shape[:2]
    for j in prange(height):
        for i in range(width):
            vig = (
                1
                - 0.12 * ((2 * i - width) / width) ** 2
                - 0.096 * ((2 * j - height) / height) ** 2
            )
            power = exposure * vig
            peak = max(0.0, buf[j, i, 0], buf[j, i, 1], buf[j, i, 2]) * power
            top = shoulder(peak, knee)
            chroma = saturation * peak / (peak + 2 * knee)
            white = (1 - saturation) * (peak / (peak + 16 * knee)) ** 1.8
            for c in range(3):
                val = max(0.0, buf[j, i, c] * power)
                # Blend toward a common RGB scale to preserve bright shell hues.
                v = top if val == peak else shoulder(val, knee)
                v += chroma * (top * val / max(peak, 1e-8) - v)
                v += white * (top - v)
                v = math.sqrt(min(1.0, v))
                result[j, i, 2 - c] = min(
                    255, max(0, round(255 * v + grain * noise[j, i] * (1.7 + 2 * v)))
                )
    return result


class Renderer:
    def __init__(self, p, camera=city.camera):
        self.buffers = FrameBuffers()
        self.camera = camera
        self.p = p
        self.cues = [Burst(c, p) for c in p["cues"]]
        self.events = np.asarray(
            [event for b in self.cues for event in b.events], dtype="f"
        )

    def frame(self, frame):
        p = self.p
        t = (frame - 1) / p["fps"]
        cam = self.camera(t, p)
        previous = self.camera(max(0.0, t - p["shutter"] / p["fps"]), p)
        photo = p["view_mode"] == "Photographic"
        active = []
        lifts = []
        lights = []
        scattered = []
        for b in self.cues:
            age = t - b.start
            if -b.lead <= age < 0:
                lifts.append((b, age))
                lift_age = age + b.lead
                if lift_age < 0.15:
                    energy = 3.0 * (1.0 - lift_age / 0.15) ** 2
                    lights.append(
                        (*b.up[0], energy, 0.46 * energy, 0.14 * energy, 6.25)
                    )
                x, y, z = b.up[int(64 * (1 + age / b.lead))]
                lights.append((x, y, z, 0.12, 0.062, 0.021, 5.0))
            if not 0 <= age < b.duration:
                continue
            u = age / b.duration
            active.append((b, u))
            pulse = max(0.0, 1 - age / 0.042) ** 2
            flux = (b.size / 3.8) ** 1.35 * (
                2.68 * pulse * np.array((1.0, 0.92, 0.78))
                + 0.24 * (1 - u) ** 2 * (b.ca + 0.11)
            )
            lights.append(
                (
                    *b.center,
                    *flux,
                    min(52.0, 9.0 + b.size**2),
                )
            )
            if b.detail and 0.015 < u < 0.97:
                # A few compact light samples move outward with the hot tips.
                # Restrict these to the volume to avoid duplicate skyline flashes.
                k = min(63, int(u * 64))
                w = u * 64 - k
                for i in range(0, len(b.xyz), max(1, len(b.xyz) // 7)):
                    pt = b.xyz[i, k] * (1 - w) + b.xyz[i, k + 1] * w
                    power = (
                        b.detail
                        * 0.23
                        * (b.samples[i, k, 0] * (1 - w) + b.samples[i, k + 1, 0] * w)
                    )
                    scattered.append((*pt, *(power * (b.ca + 0.16)), 8.0))
        haze, through = smoke.medium(self.events, t, lights + scattered, cam, p)
        sky = city.scene(t, cam, p, lights, dst=self.buffers.sky)
        light = self.buffers.light
        light.fill(0)
        atlas = np.zeros((city.BINS, W, 3), dtype="f")
        for b, age in lifts:
            ascent(light, cam, b, age, through)
            if age + b.lead < 0.13:
                x, y = city.project(b.up[0], cam)
                kick = 95 * (1 - (age + b.lead) / 0.13) ** 2
                splat(light, x, y, kick, 0.63 * kick, 0.21 * kick)
                city.radiance(atlas, cam, *b.up[0], 1.0, 0.49, 0.19, kick * 0.32)
        for b, u in active:
            shutter = p["shutter"] / (p["fps"] * b.duration)
            draw(
                light,
                b.xyz,
                b.samples,
                b.params,
                cam,
                u,
                b.ca,
                b.cb,
                b.warm,
                through,
                shutter,
                previous,
                b.detail,
                atlas,
            )
            if b.fragments is not None:
                grains(
                    light,
                    *b.fragments[:-1],
                    cam,
                    previous,
                    u,
                    b.ca,
                    b.warm,
                    through,
                    shutter,
                    atlas,
                )
            seconds = u * b.duration
            if seconds < 0.16 and np.dot(b.center - cam[0], cam[1][2]) > 0.2:
                x, y = city.project(b.center, cam)
                # A compact afterimage remains as the spokes separate. Keep the
                # much shorter illumination pulse for the smoke and water.
                pulse = 970 * max(0, 1 - seconds / 0.042) ** 2
                spot = 400 * (1 - seconds / 0.16) ** 3
                transmission = visible(through, x, y, b.center[1])
                flash = (pulse + spot) * transmission
                splat(light, x, y, flash, flash * 0.94, flash * 0.84)
                city.radiance(
                    atlas, cam, *b.center, 1.0, 0.94, 0.84, pulse * transmission * 0.065
                )
        scene = sky
        self.buffers.composite(scene, through, haze)
        light = cv.GaussianBlur(light, (5, 5), 0.49, dst=self.buffers.scratch)
        city.water(scene, cam, t, p["wind"], atlas=atlas)
        cv.add(scene, light, scene)
        city.pontoons(scene, cam, lights)
        cv.add(scene, bloom(scene, p["glow"] * (1 if photo else 0.36), p, self.buffers), scene)
        grain = self.buffers.grain(frame + 877)
        return develop(
            scene,
            2.0 ** p["exposure"] * (p["iso"] / 400 if photo else 1),
            p["latitude"] if photo else 5,
            p["highlight_color"] if photo else 1,
            p["grain"] if photo else 0,
            grain,
        )


def render(p, output, frame=None, camera=city.camera, end_frame=None):
    if (
        p["camera"] != "Waterfront"
        or not p["cues"]
        or any(c["kind"] not in simulation.PROFILES for c in p["cues"])
    ):
        raise ValueError(
            "This film pass requires a Waterfront show with supported aerial cues"
        )
    demo = Renderer(p, camera)
    last = max([p["minimum_end"]] + [c["start"] + c["duration"] - 1 for c in p["cues"]])
    if end_frame:
        last = min(last, end_frame)
    if frame is not None:
        if not 1 <= frame <= last or output.suffix.lower() != ".png":
            raise ValueError("Choose a valid frame and a PNG output")
        if not cv.imwrite(str(output), demo.frame(frame)):
            raise OSError(output)
        return
    if output.suffix.lower() != ".mp4":
        raise ValueError("Choose an MP4 destination")
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        "1920x1080",
        "-r",
        str(p["fps"]),
        "-i",
        "pipe:0",
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-crf",
        "14",
        "-preset",
        "fast",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for n in range(1, last + 1):
            proc.stdin.write(memoryview(demo.frame(n)).cast("B"))
            if not n % 24:
                print(f"{n}/{last}", flush=True)
    if proc.returncode:
        raise RuntimeError("Video encoding failed")
