"""Night harbor. Perspective projection of the OpenPyro scene for the film pass."""

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import cv2 as cv
import numpy as np
from numba import njit

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from openpyro.harbor import DURATION, shot
from openpyro.paths import strokes

cv.setNumThreads(3)
W, H = 1920, 1080
R = np.random.default_rng(745)
F = 24

with ZipFile(root / "examples/Breakwater.opyro") as z:
    show = json.loads(z.read("project.json"))


def rgb(s):
    return (
        np.array([int(s[i : i + 2], 16) for i in (1, 3, 5)], np.float32) / 255
    ) ** 2.25


def camera(t):
    xyz, aim, focal = shot(t)
    pos = np.array(xyz)
    a = math.atan2(xyz[0], -xyz[1])
    forward = np.array([0, 0, aim]) - pos
    forward /= np.linalg.norm(forward)
    right = np.array([math.cos(a), math.sin(a), 0])
    down = np.cross(forward, right)
    basis = np.stack([right, down, forward])
    return pos, basis, focal


def project(p, cam):
    pos, axes, f = cam
    loc = (p - pos) @ axes.T
    return loc[..., :2] * (f / loc[..., 2:3].clip(0.1)) + [W / 2, H / 2]


@njit(cache=True)
def splat(buf, x, y, r, g, b):
    if x < 1 or x >= buf.shape[1] - 2 or y < 1 or y >= buf.shape[0] - 2:
        return
    ix, iy = int(x), int(y)
    fx, fy = x - ix, y - iy
    for j in range(2):
        for i in range(2):
            a = (fx if i else 1 - fx) * (fy if j else 1 - fy)
            buf[iy + j, ix + i, 0] += r * a
            buf[iy + j, ix + i, 1] += g * a
            buf[iy + j, ix + i, 2] += b * a


@njit(cache=True)
def drawlights(buf, pts, colors):
    for n in range(len(pts)):
        splat(buf, pts[n, 0], pts[n, 1], colors[n, 0], colors[n, 1], colors[n, 2])


@njit(cache=True)
def streak(buf, x, y, x2, y2, r, g, b):
    dx, dy = x2 - x, y2 - y
    steps = min(150, 1 + int(math.sqrt(dx * dx + dy * dy)))
    for k in range(steps):
        s = k / steps
        splat(buf, x + s * dx, y + s * dy, r, g, b)


@njit(cache=True)
def render_paths(
    buf, tracks, randoms, center, size, cam, age, span, ca, cb, tail, style
):
    pos, axes, f = cam
    for i in range(tracks.shape[0]):
        life = span * (0.7 + 0.3 * randoms[i, 0])
        u = age / life
        if u >= 1 or u < 0:
            continue
        fade = min(1.0, (1 - u) * 3.1) ** 1.4
        flick = 0.72 + 0.28 * math.sin(34 * age + randoms[i, 2] * 17)
        if style == 1:
            flick = 0.18 + 0.82 * abs(math.sin(14 * age + randoms[i, 1] * 71)) ** 2
        gain = (0.5 + randoms[i, 3] * 1.3) * fade * flick
        if style == 2 and i > 222:
            r, g, b = 1.0, 0.75, 0.4
        else:
            r = ca[0] * (1 - u) + cb[0] * u
            g = ca[1] * (1 - u) + cb[1] * u
            b = ca[2] * (1 - u) + cb[2] * u
        phases = 18 if style != 1 else 35
        xprev = 0.0
        yprev = 0.0
        for j in range(phases + 1):
            s = j / phases
            v = u - s * tail * (0.48 + 0.52 * randoms[i, 4])
            if v < 0:
                break
            kf = min(31.9999, v * 32)
            k = int(kf)
            h = kf - k
            X = (
                center[0]
                + (tracks[i, k, 0] * (1 - h) + tracks[i, k + 1, 0] * h + v * v * 0.045)
                * size
                - pos[0]
            )
            Y = (
                center[1]
                + (tracks[i, k, 1] * (1 - h) + tracks[i, k + 1, 1] * h) * size
                - pos[1]
            )
            Z = (
                center[2]
                + (tracks[i, k, 2] * (1 - h) + tracks[i, k + 1, 2] * h) * size
                - pos[2]
            )
            depth = axes[2, 0] * X + axes[2, 1] * Y + axes[2, 2] * Z
            if depth <= 0.5:
                break
            scale = f / depth
            x = 960 + scale * (axes[0, 0] * X + axes[0, 1] * Y + axes[0, 2] * Z)
            y = 540 + scale * (axes[1, 0] * X + axes[1, 1] * Y + axes[1, 2] * Z)
            if j == 0:
                power = 28 * gain * (scale / 60) ** 1.2
                splat(
                    buf,
                    x,
                    y,
                    power * (r + 0.18),
                    power * (g + 0.12),
                    power * (b + 0.065),
                )
            else:
                sparkle = (math.sin(kf * 13.4 + randoms[i, 3] * 76) + 1) * 0.5
                power = (
                    (1 - s) ** 1.65
                    * gain
                    * (0.5 + 1.8 * sparkle**2)
                    * (scale / 60) ** 0.6
                )
                if style == 1:
                    power *= 0.28 + 1.9 * sparkle**3
                if style == 2:
                    power *= 0.42
                streak(buf, xprev, yprev, x, y, power * r, power * g, power * b)
                if sparkle > 0.7:
                    fleck = power * 2.9
                    splat(
                        buf,
                        x + math.cos(kf * 7 + i) * s * 4,
                        y + math.sin(kf * 5 + i) * s * 3,
                        fleck * r,
                        fleck * g,
                        fleck * b,
                    )
            xprev, yprev = x, y


cues = []
for c in show["cues"]:
    paths = np.array(list(strokes(c["kind"], c["seed"])), np.float32)
    center = np.array([c["x"], c["y"], c["z"]], dtype=np.float64)
    cues.append(
        (
            c,
            paths,
            R.random((len(paths), 5)),
            center,
            rgb(c["color"]),
            rgb(c["end_color"]),
        )
    )
# Build perspective city blocks, with individual windows.
blocks = []
for layer in range(3):
    y = 44 - 10 * layer
    x = -125
    while x < 125:
        w = R.uniform(0.45, 1.8)
        d = R.uniform(0.6, 1.45)
        h = R.uniform(0.35, 2.6) * [1.72, 1, 0.51][layer]
        if R.random() < 0.092 and layer != 2:
            h *= 1.65
        y0 = y + R.uniform(-1, 1.4)
        pts = []
        cols = []
        heat = R.random()
        hue = np.array([1, 0.55, 0.21]) if heat > 0.49 else np.array([0.35, 0.67, 1.0])
        for iz in range(1, int(h / 0.116)):
            for ix in range(1, int(w / 0.089)):
                if R.random() < 0.22:
                    pts.append((x + ix * 0.089, y0, iz * 0.116))
                    cols.append(hue * R.uniform(0.03, 1.05) ** 3 * 0.7)
        if R.random() < 0.25:
            pts.append((x + w * 0.5, y0, h + 0.05))
            cols.append([1.65, 0.022, 0.003])
        boxes = np.array(
            [
                [x, y0, 0],
                [x, y0, h],
                [x + w, y0, h],
                [x + w, y0, 0],
                [x + w, y0 + d, 0],
                [x + w, y0 + d, h],
                [x, y0 + d, h],
                [x, y0 + d, 0],
            ]
        )
        blocks.append(
            (boxes, np.array(pts).reshape(-1, 3), np.array(cols).reshape(-1, 3), layer)
        )
        x += w + R.uniform(0.01, 0.25)


# Waterfront and a suspension bridge with illuminated cables.
def xyz(x, y, z):
    return np.column_stack(np.broadcast_arrays(x, y, z))


bankx = R.uniform(-120, 120, 6200)
bank = xyz(bankx, R.uniform(19, 22, len(bankx)), R.uniform(0.035, 0.19, len(bankx)))
bankcolors = (
    R.choice(
        np.array([[1, 0.53, 0.18], [0.44, 0.75, 1], [1, 0.28, 0.06], [0.57, 0.82, 1]]),
        size=len(bank),
        axis=0,
    )
    * R.random((len(bank), 1)) ** 3
    * 3
)
bridgex = np.arange(-42, 42, 0.062)
tower = 8.8


def curve(x):
    return 0.92 + 1.83 * (np.minimum(abs(abs(x) - tower), tower) / tower - 1) ** 2


bridge = xyz(bridgex, 13, curve(bridgex))
rail = xyz(bridgex, 13, 0.77)
stars = R.normal(size=(18000, 3))
stars /= np.linalg.norm(stars, axis=1, keepdims=True)
stars *= 8000
stars = stars[stars[:, 2] > 0]
starcol = (R.uniform(0, 1, (len(stars), 1)) ** 6) * np.array([0.33, 0.42, 0.55])


def fractal(h, w):
    n = np.zeros((h, w), np.float32)
    for k in range(7):
        q = 2**k
        n += (
            cv.resize(
                R.normal(size=(3 * q, 5 * q)).astype(np.float32),
                (w, h),
                interpolation=cv.INTER_CUBIC,
            )
            * 0.71**k
        )
    return n


mist = fractal(560, 1024)
skytex = fractal(500, 2600)
skytex = (skytex - skytex.min()) / (skytex.max() - skytex.min())


def blur(src, k):
    result = src
    for _ in range(k):
        result = cv.pyrDown(result)
    return cv.resize(
        cv.GaussianBlur(result, (5, 5), 1.15),
        (src.shape[1], src.shape[0]),
        interpolation=cv.INTER_LINEAR,
    )


def silhouette(buf, points, color):
    cv.fillConvexPoly(buf, np.round(points).astype(np.int32), color)


def city(buf, cam):
    for boxes, pts, cols, layer in blocks:
        p = project(boxes, cam)
        if p[:, 0].max() < 0 or p[:, 0].min() > W:
            continue
        tone = (
            (0.00062, 0.00135, 0.0031)
            if layer == 2
            else ((0.0033, 0.0058, 0.011) if layer == 0 else (0.0016, 0.0028, 0.0052))
        )
        silhouette(buf, cv.convexHull(p.astype(np.float32)).reshape(-1, 2), tone)
        if len(pts):
            drawlights(buf, project(pts, cam), cols)
    drawlights(buf, project(bank, cam), bankcolors)
    deck = project(rail, cam)
    cv.polylines(
        buf, [np.round(deck).astype(np.int32)], False, (0.001, 0.0015, 0.0027), 5
    )
    for x in (-tower, tower):
        for dx in (-0.09, 0.09):
            a = project(xyz(x + dx, 13, np.array([0, 3.01])), cam)
            cv.line(
                buf,
                tuple(np.int32(a[0])),
                tuple(np.int32(a[1])),
                (0.0013, 0.0015, 0.003),
                5,
            )
            cv.line(
                buf,
                tuple(np.int32(a[0] + [2, 0])),
                tuple(np.int32(a[1] + [2, 0])),
                (0.28, 0.13, 0.043),
                1,
            )
        p = project(xyz(x, 13, np.linspace(2.99, 3.06, 8)), cam)
        drawlights(buf, p, np.tile([2.0, 0.04, 0.018], (len(p), 1)))
    arc = project(bridge, cam)
    for a, b in zip(arc[::10], deck[::10]):
        cv.line(buf, tuple(np.int32(a)), tuple(np.int32(b)), (0.021, 0.031, 0.041), 1)
    drawlights(buf, arc, np.tile([1.7, 1.1, 0.58], (len(arc), 1)))
    drawlights(buf, deck, np.tile([0.52, 0.31, 0.11], (len(deck), 1)))
    drawlights(buf, deck[::8], np.tile([2.0, 1.55, 0.8], (len(deck[::8]), 1)))


def art(t):
    cam = camera(t)
    pos, axes, f = cam
    horizon = round(540 + f * axes[2, 2] / (-axes[1, 2]))
    horizon = np.clip(horizon, 0, H)

    sy, sx = np.mgrid[0:270, 0:480].astype(np.float32)
    v = np.clip((horizon - sy * 4) / 820, 0, 1)[:, :, None]
    sky = np.array([0.00038, 0.00079, 0.0026], np.float32) + (1 - v) ** 3 * np.array(
        [0.0095, 0.017, 0.033], np.float32
    )
    shift = round(750 + 800 * math.atan2(axes[2, 0], axes[2, 1]) + t * 1.8)
    noise = skytex[90:360, shift : shift + 480, None]
    sky = sky * (0.59 + 0.72 * noise)
    buf = cv.resize(sky, (W, H))
    valid = (stars - pos) @ axes[2] > 100
    drawlights(buf, project(stars[valid], cam), starcol[valid])

    def coast(y):
        edge = project(xyz(np.array([-16.0, 16.0]), y, 0.0), cam)
        return np.clip(
            edge[0, 1]
            + (np.arange(W, dtype=np.float32) - edge[0, 0])
            * np.diff(edge[:, 1])[0]
            / np.diff(edge[:, 0])[0],
            1,
            H,
        ).astype(np.float32)

    ground = coast(48)
    buf[np.arange(H)[:, None] >= ground] = [0.0011, 0.002, 0.0048]
    city(buf, cam)
    haze = np.zeros((270, 480, 3), np.float32)
    dots = np.zeros_like(buf)
    for c, paths, randoms, center, ca, cb in cues:
        age = t - (c["start"] - 1) / F
        dur = c["duration"] / F
        if age < -1.35 or age > dur + 1.6:
            continue
        size = c["size"]
        x, y = project(center, cam) / 4
        depth = np.dot(center - pos, axes[2])
        radius = f * size / depth / 4
        if age < 0:
            fly = 1 + age / 1.35
            if fly < 0:
                continue
            v = np.linspace(0, fly, 145)
            lift = xyz(
                center[0] + 0.54 * np.sin(v * 3.14159),
                center[1] + 1 - v,
                0.36 + (center[2] - 0.36) * (v * 1.42 - 0.42 * v * v),
            )
            xy = project(lift, cam)
            intensity = np.exp((v - fly) * 16)[:, None] * np.array([4, 1.7, 0.48])
            drawlights(dots, xy, intensity)
            drawlights(dots, xy[-1:], np.array([[28.0, 19.0, 8.0]]))
            continue
        style = {"Kamuro": 1, "Pistil": 2, "Dahlia": 0, "Spider": 3}[c["kind"]]
        if age < dur:
            render_paths(
                dots,
                paths,
                randoms,
                center,
                size,
                cam,
                age,
                dur,
                ca,
                cb,
                [0.18, 0.36, 0.054, 0.14][style],
                style,
            )
        # Backlit smoke grows behind each burst and drifts above the water.
        q = age / dur
        d2 = (sx - x - 4.2 * age) ** 2 + (sy - y + 1.7 * age) ** 2
        sm = mist[130:400, 150 + int(t * 2) : 630 + int(t * 2)]
        scatter = (
            np.exp(-d2 / (max(5.0, radius * (0.51 + 0.43 * q)) ** 2))
            * (0.0016 + 0.014 * math.exp(-3.9 * q))
            * max(0, 1.3 - q)
        )
        flash = math.exp(-age * 15)
        halo = np.exp(-d2 / max(24, (radius * 0.44) ** 2)) * flash * 0.27
        haze += (scatter * (np.maximum(0.12, 0.89 + sm * 0.4) ** 2) + halo)[
            :, :, None
        ] * (ca + 0.06)
        if age < 0.23:
            drawlights(
                dots,
                project(center[None, :], cam),
                np.array([[8500.0, 6400.0, 4000.0]]) * flash,
            )
    lit = cv.GaussianBlur(dots, (5, 5), 0.82)
    lit += blur(dots, 2) * 0.52 + blur(dots, 4) * 0.47 + blur(dots, 6) * 0.57
    base = cv.GaussianBlur(buf, (5, 5), 0.68)
    base += blur(buf, 2) * 0.36 + blur(buf, 4) * 0.19
    scenelight = lit + cv.resize(haze, (W, H))
    out = base + scenelight
    shore = coast(12.9)
    sea = int(shore.min())
    if sea < H:
        # Sample the reflected scene along rippled, perspective-compressed wave fronts.
        hh = H - sea
        wy, wx = np.mgrid[0:hh, 0:W].astype(np.float32)
        wy += sea - shore[None, :]
        wave = cv.remap(
            mist,
            wx * 0.31 + t * 4.2,
            wy * 1.67 + t * 5.2,
            cv.INTER_LINEAR,
            borderMode=cv.BORDER_WRAP,
        )
        chop = cv.remap(
            skytex,
            wx * 0.08 - t * 1.2,
            wy * 0.56 + t * 3.1,
            cv.INTER_LINEAR,
            borderMode=cv.BORDER_WRAP,
        )
        shimmer = np.sin(wave * 3.4 + chop * 12 + wy * 0.28 + t * 2)
        amount = (wy + 4) / (hh + 4)
        row = (
            shore[None, :]
            - 1
            - wy * (1.0 + 1.22 * amount)
            + shimmer * (4 + 52 * amount)
            + wave * amount * 45
        )
        col = wx + wave * (2 + 4 * amount)
        mirror = cv.remap(
            cv.GaussianBlur(out, (9, 9), 2.25),
            col,
            row,
            cv.INTER_LINEAR,
            borderMode=cv.BORDER_REFLECT_101,
        )
        sheen = (0.055 + 0.45 * ((shimmer + 1) * 0.5) ** 3) * (0.84 - 0.38 * amount)
        bands = cv.resize(
            cv.GaussianBlur(cv.resize(out[:sea], (480, 48)), (3, 31), 9), (W, hh)
        )
        reflected = (
            scenelight[sea:]
            + mirror * sheen[:, :, None]
            + bands * (0.012 + 0.06 * (shimmer[:, :, None] + 1) ** 2)
            + np.array([0.0004, 0.0011, 0.0022], np.float32)
        )
        np.copyto(out[sea:], reflected, where=(wy >= 0)[:, :, None])
    return tonemap(out, min(1, max(0, (DURATION - t) / 1.35)))


@njit(cache=True)
def tonemap(frame, fade):
    result = np.empty(frame.shape, np.uint8)
    for y in range(frame.shape[0]):
        for x in range(frame.shape[1]):
            vig = 1 - 0.23 * ((x - 960) / 960) ** 2 - 0.19 * ((y - 540) / 540) ** 2
            for c in range(3):
                value = max(0, frame[y, x, c] * vig)
                value = math.sqrt(value / (1 + value))
                result[y, x, 2 - c] = min(255, round(255 * fade * value))
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Render the Breakwater film pass without music."
    )
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--frame", type=int, help="Render a single frame, from 1 to 624, as a PNG"
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file")
    if args.frame is not None:
        if not 1 <= args.frame <= DURATION * F or args.output.suffix.lower() != ".png":
            parser.error("Use --frame 1 through 624 with a .png output")
        if not cv.imwrite(str(args.output), art((args.frame - 1) / F)):
            raise OSError("Frame could not be written")
        return
    if args.output.suffix.lower() != ".mp4":
        parser.error("Provide an .mp4 destination")
    command = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(F),
        "-i",
        "pipe:0",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "15",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(args.output),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for i in range(DURATION * F):
            encoder.stdin.write(art(i / F).tobytes())
            if i % F == 0:
                print(f"{i // F} / {DURATION} s", flush=True)
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg failed")


if __name__ == "__main__":
    main()
