"""CPU film pass for Sky Run. Use --check, --frame N or render the full cut."""

import argparse
import math
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np
from numba import njit

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from examples import film, sky_run
from examples import film_smoke as smoke
from examples.film import H, W, segment, splat
from examples.film_fire import Torch
from examples.film_valley import Valley, project
from openpyro import model, physics
from openpyro.paths import FANS

out, stem = sky_run.out, sky_run.stem
GROUNDED = FANS + ("Fountain", "Comet")


@njit(cache=True)
def visible(trans, x, y, depth):
    return smoke.sample(
        trans,
        min(478.99, max(0.0, x * 0.25 - 0.5)),
        min(53.99, max(0.0, depth / 0.39)),
        min(268.99, max(0.0, y * 0.25 - 0.5)),
    )


@njit(cache=True)
def pixel(path, u, cam):
    eye, axis, f = cam
    step = u * (len(path) - 1)
    i = min(len(path) - 2, int(step))
    w = step - i
    x = path[i, 0] * (1 - w) + path[i + 1, 0] * w - eye[0]
    y = path[i, 1] * (1 - w) + path[i + 1, 1] * w - eye[1]
    z = path[i, 2] * (1 - w) + path[i + 1, 2] * w - eye[2]
    d = axis[2, 0] * x + axis[2, 1] * y + axis[2, 2] * z
    zoom = f / max(0.08, d)
    return (
        W / 2 + (axis[0, 0] * x + axis[0, 1] * y + axis[0, 2] * z) * zoom,
        H / 2 + (axis[1, 0] * x + axis[1, 1] * y + axis[1, 2] * z) * zoom,
        d,
    )


@njit(cache=True)
def sparks(
    buf, paths, samples, timing, cam, prev, t, shutter, ca, cb, warm, trans, dust
):
    """Integrate a moving head over the shutter, never join unrelated samples."""
    for i in range(len(paths)):
        width, tail, life, release, span = timing[i]
        u = (t - release) / span
        if u <= 0 or u >= life:
            continue
        at = u * (paths.shape[1] - 1)
        j = min(paths.shape[1] - 2, int(at))
        f = at - j
        energy = samples[i, j, 0] * (1 - f) + samples[i, j + 1, 0] * f
        if energy < 0.0005:
            continue
        heat = samples[i, j, 1] * (1 - f) + samples[i, j + 1, 1] * f
        x, y, d = pixel(paths[i], u, cam)
        if d <= 0.18 or not (-300 < x < W + 300 and -300 < y < H + 300):
            continue
        old = max(0, u - shutter / span)
        ox, oy, od = pixel(paths[i], old, prev)
        if od <= 0.18:
            continue
        transmission = visible(trans, x, y, d)
        distance = min(5.0, 9 / d)
        power = energy * transmission * distance**1.34
        if shutter > 0:
            power *= min(1, (t - release) / shutter)
        diameter = min(3.6, width * (0.86 + distance * 0.42) * (1 - 0.36 * heat))
        if dust:
            # Silver and gold spall become amber, then red, as they cool.
            mix = 0.34 + warm * 0.63
            r = ca[0] * (1 - mix) + mix
            g = ca[1] * (1 - mix) + mix * (0.018 + (1 - heat) ** 1.42)
            b = ca[2] * (1 - mix) + mix * (1 - heat) ** 4
            power *= 81
        else:
            mix = min(1.0, heat * 0.81)
            white = 0.027 + 0.34 * math.exp(-u * 32)
            r = ca[0] + (cb[0] - ca[0]) * mix + white
            g = ca[1] + (cb[1] - ca[1]) * mix + white * 0.81
            b = ca[2] + (cb[2] - ca[2]) * mix + white * 0.51
            if warm > 0.6:
                g *= 1 - 0.76 * heat**2
                b *= 1 - 0.93 * heat
            power *= 99
            # Phase is tied to the star, never the render frame. A hot core
            # and two uneven lobes share the shutter and the energy budget.
            phase = 2.39996 * i + width
            pulse = math.sin(phase + u * 97) + 0.45 * math.sin(173 * u - phase)
            pale = 0.14 * max(0.0, math.cos(phase * 7.31)) ** 16
            r = r * (1 + 0.065 * math.sin(phase)) + pale
            g = g * (1 + 0.086 * math.cos(phase)) + pale
            b = b * (1 - 0.07 * math.sin(phase)) + pale
            envelope = min(0.34, tail * 6) * (1 - heat) * (0.8 + 0.13 * pulse)
            for side in (-1, 1):
                angle = phase + side * 1.87 + pulse
                size = diameter * (0.64 + 0.17 * side * pulse)
                ax, ay = size * math.cos(angle), size * math.sin(angle)
                segment(
                    buf,
                    ox + ax,
                    oy + ay,
                    x + ax,
                    y + ay,
                    r,
                    g * 0.81,
                    b * 0.61,
                    power * envelope * (0.5 + side * 0.15 * pulse),
                    diameter,
                )
            power *= 1 - envelope
            # Resolve only the young wake along the actual curved path.
            # Gas deposited at each point fades independently of head motion.
            wake = min(u, 0.046, tail * 0.78)
            # Resolve the flame front separately from the detached grains.
            # Projected length must stay proportional to the burning head
            # even when a tracking camera flies beside a very fast star.
            tx, ty, td = pixel(paths[i], u - wake, cam)
            reach = diameter * (2.0 + 9.0 * min(1, tail * 17))
            wake *= min(1.0, reach / max(0.01, math.hypot(tx - x, ty - y)))
            last_x, last_y = x, y
            for step in range(1, 7):
                age = step / 6
                q = u - age * wake
                tx, ty, td = pixel(paths[i], q, cam)
                if td <= 0.18:
                    break
                # Coherent lateral ripples grow as hot gas leaves the core.
                dx, dy = tx - x, ty - y
                shear = 0.14 * age * math.sin(phase + pulse + age * 9)
                tx -= shear * dy
                ty += shear * dx
                length = math.hypot(tx - last_x, ty - last_y)
                if length > 100:
                    break
                at = q * (paths.shape[1] - 1)
                k = int(at)
                glow = samples[i, k, 0] + (at - k) * (
                    samples[i, k + 1, 0] - samples[i, k, 0]
                )
                amount = min(1, glow / (energy + 0.001))
                amount *= (1.08 - age) ** 2 * (0.8 + 0.2 * math.sin(phase + 337 * q))
                segment(
                    buf,
                    last_x,
                    last_y,
                    tx,
                    ty,
                    r,
                    g * (1 - 0.43 * age),
                    b * (1 - 0.81 * age),
                    power * min(0.065, tail * 1.4) * length * amount,
                    diameter * (1.12 - 0.75 * age),
                )
                last_x, last_y = tx, ty
        segment(buf, ox, oy, x, y, r, g, b, power, diameter)
        splat(buf, x, y, r * power * 0.13, g * power * 0.13, b * power * 0.13)


@njit(cache=True)
def flash_core(buf, x, y, radius, flux):
    # Unresolved burning debris at the break. Reserve the wide optical
    # response for the very brief high-energy pulse.
    extent = 6 * radius
    for j in range(max(0, int(y - extent)), min(H, int(y + extent) + 1)):
        for i in range(max(0, int(x - extent)), min(W, int(x + extent) + 1)):
            d = ((i - x) ** 2 + (j - y) ** 2) / radius**2
            k = flux * (math.exp(-d) + 0.021 * math.exp(-0.14 * d))
            buf[j, i, 0] += k
            buf[j, i, 1] += k * 0.81
            buf[j, i, 2] += k * 0.52


class Shell(film.Burst):
    def __init__(self, c, p):
        super().__init__(c, p, lift_from=(c["x"] - 0.35, c["y"] - 0.22, 0.12))
        if self.kind in GROUNDED:
            self.lead = 0.0
            main = list(zip((self.xyz - self.center) / self.size, self.params[:, 2]))
            self.events = list(smoke.deposits(c, main, self.up, 0, p["fps"]))
        # A longer-lived central remnant reveals previous breaks on the next flash.
        else:
            self.events.append(
                (
                    self.start,
                    *self.center,
                    self.size * 0.235,
                    0.76,
                    0,
                    0,
                    0.14,
                    0.06,
                    0.30,
                )
            )
        self.main = (
            self.xyz,
            self.samples,
            np.column_stack((self.params, np.ones(len(self.xyz)))),
        )
        self.grains = None
        if self.fragments is not None:
            d = self.fragments
            # Deposit a bounded stratified sample of late fragments, with
            # their actual flight direction. Events outlive the shell.
            late = np.flatnonzero(d.release > 0.55)
            for k in late[:: max(1, (len(late) + 7) // 8)]:
                dt = max(1e-5, d.duration[k] * self.duration)
                velocity = (
                    (d.points[k, 1] - d.points[k, 0]) * (len(d.points[k]) - 1) / dt
                )
                self.events.append(
                    (
                        self.start + self.duration * d.release[k],
                        *d.points[k, 0],
                        0.05 * self.size,
                        0.22 * d.radius[k],
                        *np.clip(velocity * 0.11, -1, 1),
                        0.03,
                        0.16,
                    )
                )
            self.grains = (
                d.points,
                np.stack([d.energy, d.heat], axis=2),
                np.column_stack(
                    (d.radius, d.tail, np.ones(len(d.radius)), d.release, d.duration)
                ),
            )

    def lights(self, age):
        if age < 0:
            pos = self.up[int((1 + age / self.lead) * 64)]
            k = 0.29 + 2.1 * math.exp(-(age + self.lead) * 18)
            return [(*pos, k, k * 0.44, k * 0.12, 17)]
        u = age / self.duration
        flash = math.exp(-age * 24) if self.lead else 0
        color = self.ca + np.array([0.058, 0.036, 0.012])
        flux = (0.53 * color * (1 - u) ** 2 + flash * np.array([13, 11.1, 8.5])) * (
            self.size / 4
        ) ** 2
        if not self.lead:
            flux *= 0.42
        lamps = [(*self.center, *flux, 136)]
        k = min(63, int(u * 64))
        w = u * 64 - k
        for i in range(0, len(self.xyz), max(1, len(self.xyz) // 11)):
            xyz = self.xyz[i, k] * (1 - w) + self.xyz[i, k + 1] * w
            energy = self.samples[i, k, 0] * (1 - w) + self.samples[i, k + 1, 0] * w
            lamps.append((*xyz, *(0.19 * min(2.6, energy) * color), 12))
        return lamps

    def draw(self, buf, cam, prev, age, shutter, trans):
        if age < 0:
            u = 1 + age / self.lead
            at = np.linspace(max(0, u - 0.17), u, 27) * 64
            pts = np.stack(
                [np.interp(at, np.arange(65), axis) for axis in self.up.T], axis=1
            )
            xy, depth = project(pts, cam)
            for i in range(1, len(xy)):
                if min(depth[i - 1], depth[i]) < 0.15:
                    continue
                x, y = xy[i]
                k = (i / 26) ** 2.5 * visible(trans, x, y, depth[i])
                k *= 0.58 + 0.42 * math.cos(at[i] * 1.7 + self.center[1])
                segment(buf, *xy[i - 1], x, y, 1, 0.54, 0.15, k * 13, 1.15)
                if i == 26:
                    splat(buf, x, y, 85 * k, 57 * k, 29 * k)
            return
        u = age / self.duration
        args = (
            cam,
            prev,
            u,
            shutter / self.duration,
            self.ca,
            self.cb,
            self.warm,
            trans,
        )
        sparks(buf, *self.main, *args, False)
        if self.grains:
            sparks(buf, *self.grains, *args, True)
        if self.lead and age < 0.18:
            xy, d = project(self.center[None, :], cam)
            if d[0] > 0.15:
                x, y = xy[0]
                k = math.exp(-age * 42) * visible(trans, x, y, d[0])
                radius = min(52, cam[2] * self.size * (0.024 + age * 0.24) / d[0])
                flash_core(buf, x, y, radius, 56 * k)
                # The second phase follows expanding lobes of actual stars.
                cloud = (1 - math.exp(-age * 75)) * math.exp(-age * 26)
                tips, depths = project(self.xyz[::11, int(64 * u)], cam)
                for (sx, sy), depth in zip(tips, depths):
                    if depth > 0.3:
                        flash_core(
                            buf,
                            x + 0.46 * (sx - x),
                            y + 0.46 * (sy - y),
                            radius * 0.51,
                            3.4 * cloud * visible(trans, sx, sy, depth),
                        )


class Renderer:
    @physics.show_scope
    def __init__(self, show):
        self.p = show
        self.last = max(
            [show["minimum_end"]]
            + [c["start"] + c["duration"] - 1 for c in show["cues"]]
        )
        self.tail = physics.options()["tail"]
        self.last += round(self.tail * show["fps"])
        self.torches = [
            Torch(
                c, show["fps"], show["wind"], show["turbulence"], show["ember_density"]
            )
            for c in show["cues"]
            if c["kind"] in model.FLAMES
        ]
        self.shells = [
            Shell(c, show) for c in show["cues"] if c["kind"] not in model.FLAMES
        ]
        self.events = np.asarray(
            [e for b in self.shells + self.torches for e in b.events], dtype="f"
        )
        self.valley = Valley()

    def frame(self, n):
        with physics.configure(**self.p.get("physics", {})):
            return self._frame(n)

    def _frame(self, n):
        p = self.p
        t = (n - 1) / p["fps"]
        shutter = p["shutter"] / p["fps"]
        cam = sky_run.camera(t, p)
        prev = sky_run.camera(max(0, t - shutter), p)
        active = [
            (b, t - b.start) for b in self.shells if -b.lead <= t - b.start < b.duration
        ]
        ground, lights = [], []
        for a in self.torches:
            ground.extend(a.lights(t))
        lights.extend(ground)
        for b, age in active:
            lamps = b.lights(age)
            lights.extend(lamps)
            ground.append(lamps[0])
        haze, trans = smoke.medium(self.events, t, lights, cam, p, flying=True)
        sky = self.valley.scene(t, cam, ground)
        cv.multiply(
            sky, cv.cvtColor(cv.resize(trans[-1], (W, H)), cv.COLOR_GRAY2RGB), sky
        )
        cv.add(sky, cv.resize(haze, (W, H)), sky)
        light = np.zeros_like(sky)
        for b, age in active:
            b.draw(light, cam, prev, age, shutter, trans)
        if self.tail:
            for b in self.shells:
                age = t - b.start
                if b.grains and b.duration <= age < b.duration + self.tail:
                    sparks(
                        light,
                        *b.grains,
                        cam,
                        prev,
                        age / b.duration,
                        shutter / b.duration,
                        b.ca,
                        b.cb,
                        b.warm,
                        trans,
                        True,
                    )
        for a in self.torches:
            a.draw(sky, light, cam, prev, t, shutter, trans, project)
        cv.add(sky, cv.GaussianBlur(light, (5, 5), 0.63), sky)
        cv.add(sky, film.bloom(sky, p["glow"], p), sky)
        if self.last - n < 16:
            sky *= (self.last - n) / 16
        noise = np.random.default_rng(n + 101).standard_normal((H, W), dtype="f")
        return film.develop(
            sky,
            2 ** p["exposure"],
            p["latitude"],
            p["highlight_color"],
            p["grain"],
            noise,
        )


def encode(renderer):
    import imageio_ffmpeg

    from examples.sky_sound import soundtrack

    with TemporaryDirectory(dir=out) as tmp:
        audio = Path(tmp) / "effects.wav"
        soundtrack(renderer.p, renderer.last, audio)
        cmd = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{W}x{H}",
            "-r",
            str(renderer.p["fps"]),
            "-i",
            "pipe:0",
            "-i",
            str(audio),
            "-c:v",
            "libx264",
            "-threads",
            "5",
            "-crf",
            "15",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            # Leave headroom for intersample peaks when decoding AAC.
            "-af",
            "volume=-3.2dB",
            "-c:a",
            "aac",
            "-b:a",
            "320k",
            "-movflags",
            "+faststart",
            str(Path(tmp) / (stem + ".mp4")),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            for n in range(1, renderer.last + 1):
                proc.stdin.write(renderer.frame(n).tobytes())
                if n % 30 == 0:
                    print(n, renderer.last, flush=True)
        if proc.returncode:
            raise RuntimeError("Encoding failed")
        (Path(tmp) / (stem + ".mp4")).replace(out / (stem + ".mp4"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true")
    group.add_argument("--frame", nargs="+", type=int)
    args = parser.parse_args()
    out.mkdir(exist_ok=True)
    renderer = Renderer(sky_run.project())
    if args.check or args.frame:
        frames = []
        for n in args.frame or (
            11,
            21,
            25,
            32,
            64,
            103,
            142,
            177,
            219,
            264,
            313,
            351,
            391,
            426,
            478,
            522,
            533,
            551,
            586,
            617,
            635,
            662,
            679,
            682,
        ):
            start = time.monotonic()
            frame = renderer.frame(n)
            if args.frame:
                cv.imwrite(str(out / f"sky-{n}.png"), frame)
            else:
                frames.append(cv.resize(frame, (480, 270), interpolation=cv.INTER_AREA))
            print(n, round(time.monotonic() - start, 3), flush=True)
        if args.check:
            cv.imwrite(
                str(out / "sky-embers-check.jpg"),
                np.vstack(
                    [np.hstack(frames[i : i + 3]) for i in range(0, len(frames), 3)]
                ),
            )
    else:
        encode(renderer)
