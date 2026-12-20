"""Full HD CPU pass. Run quartet_motion.py in Blender first, then this with Python."""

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
from openpyro.paths import strokes

out = root / "dist"
with ZipFile(out / "Quartet.opyro") as archive:
    cues = json.loads(archive.read("project.json"))["cues"]
data = np.load(out / "Quartet-motion.npz")
cam, smoke = data["camera"], data["smoke"]
W, H = 1920, 1080
cv.setNumThreads(4)
rng = np.random.default_rng(245)


def project(p):
    clip = p @ cam[:, :3].T + cam[:, 3]
    return (clip[..., :2] / clip[..., 3:4] * [1, -1] + 1) * [960, 540]


def color(s):
    return np.array([int(s[i : i + 2], 16) / 255 for i in (1, 3, 5)]) ** 2.3


tracks = []
for cue in cues:
    origin = np.array([cue[k] for k in "xyz"])
    paths = np.array(list(strokes(cue["kind"], cue["seed"])))
    xyz = origin + cue["size"] * paths
    tracks.append(
        (
            project(xyz),
            rng.random((len(paths), 7)),
            color(cue["color"]),
            color(cue["end_color"]),
        )
    )


@njit(cache=True)
def dot(img, x, y, c, power):
    if x < 1 or y < 1 or x >= 1918 or y >= 1078:
        return
    ix, iy = int(x), int(y)
    for j in range(2):
        for i in range(2):
            w = power * (1 - abs(x - ix - i)) * (1 - abs(y - iy - j))
            for k in range(3):
                img[iy + j, ix + i, k] += w * c[k]


@njit(cache=True)
def sparks(img, paths, rand, hot, cool, u, kind):
    fan = kind == 0
    for i in range(len(paths)):
        main = fan and i % 13 == 0
        life = 1.0 if fan else 0.82 + 0.18 * rand[i, 0]
        t = u / life
        if t <= 0 or t >= 1:
            continue
        v = 1 - (1 - t) ** 1.45
        if fan:
            v = 1 - (1 - t) ** 2.35
        power = min(1.0, (1 - t) * 3.9) ** 2 * (0.65 + rand[i, 1] * 0.85)
        length = (0.48 if fan else 0.37) * (0.65 + 0.35 * rand[i, 2])
        if fan and t > 0.53:
            power *= max(0.0, 1 - (t - 0.53) * 2.1) ** 2
            length *= max(0.1, 1 - (t - 0.53) * 1.85)
        if main:
            length = 0.59 * min(1.0, (1 - t) * 2.15)
        elif fan:
            power *= 0.26
        steps = 150 if fan else 90
        col = hot * (1 - t * t) + cool * t * t
        x0 = y0 = 0.0
        for j in range(steps + 1):
            s = j / steps
            a = (v - s * length) * 40
            if a < 0:
                break
            k = min(39, int(a))
            w = a - k
            x = paths[i, k, 0] * (1 - w) + paths[i, k + 1, 0] * w
            y = paths[i, k, 1] * (1 - w) + paths[i, k + 1, 1] * w
            if fan:
                y += 155 * max(0.0, t - 0.46) ** 2 * (1 + rand[i, 4])
            flick = 0.5 + 0.5 * math.sin(a * 12.3 + i * 71.59)
            if j == 0:
                dot(img, x, y, col + 0.14, power * (125 if main else 19))
            else:
                lum = power * (1 - s) ** 1.9
                if main:
                    lum *= 12
                elif fan:
                    lum *= 0.06 + 4 * flick**7
                elif kind == 3:
                    lum *= 0.26 + 2.3 * flick**3
                else:
                    lum *= 2.25 + 0.85 * flick
                dx, dy = x - x0, y - y0
                d = math.sqrt(dx * dx + dy * dy)
                count = 1 + int(d * 2)
                for n in range(count):
                    dot(
                        img,
                        x0 + dx * n / count,
                        y0 + dy * n / count,
                        col,
                        lum * d / count,
                    )
                if fan or kind == 3:
                    for q in range(3 if fan else 1):
                        phase = a * 8.67 + i * 41.23 + q * 13.21
                        spread = (2 + 19 * s) * math.sin(phase * 2.71)
                        if math.sin(phase) > 0.58:
                            dot(
                                img,
                                x + spread * math.cos(phase * 4),
                                y + spread * math.sin(phase * 4) + 22 * s * s,
                                col,
                                power * (1 - s) ** 1.4 * flick**2 * 8,
                            )
            x0, y0 = x, y


# Project each animated smoke ellipsoid's covariance and integrate its soft density.
@njit(cache=True)
def clouds(buf, centers, axes, opacity):
    for i in range(len(centers)):
        x, y = centers[i]
        a, b, c = 1.0, 0.0, 1.0
        for k in range(3):
            dx, dy = axes[i, k]
            a += dx * dx
            c += dy * dy
            b += dx * dy
        det = a * c - b * b
        for j in range(
            max(0, int(y - math.sqrt(c))), min(540, int(y + math.sqrt(c)) + 1)
        ):
            for h in range(
                max(0, int(x - math.sqrt(a))), min(960, int(x + math.sqrt(a)) + 1)
            ):
                dx, dy = h - x, j - y
                r = (c * dx * dx - 2 * b * dx * dy + a * dy * dy) / det
                if r < 1:
                    buf[j, h] += opacity[i] * (1 - r) ** 3


Y, X = np.mgrid[:540, :960].astype("f")


def noise():
    return sum(
        cv.resize(
            rng.standard_normal((k, 2 * k)).astype("f"),
            (1200, 720),
            interpolation=cv.INTER_CUBIC,
        )
        * (9 / k) ** 0.48
        for k in (9, 18, 36, 72, 144, 288)
    )


field = noise()
warp = noise()
sky = np.array([0.0007, 0.0013, 0.0038], "f") + (Y[:, :, None] / 540) ** 2 * np.array(
    [0.008, 0.014, 0.029], "f"
)
sky *= np.clip(1 + field[:540, :960, None] * 0.055, 0.6, 1.3)
sky = cv.resize(sky, (W, H))
for i, d in enumerate((31, 22, 15)):
    x = np.linspace(-50, 50, 1001)
    z = (
        -1.6
        + 0.38 * i
        + 0.35 * np.sin(0.19 * x + i)
        + 0.19 * np.sin(0.54 * x + 2 * i)
        + 0.08 * np.cos(1.4 * x)
    )
    pts = project(np.stack((x, np.full_like(x, d), z), axis=1))
    cv.fillPoly(
        sky,
        [np.vstack((pts, [4000, 1500], [-4000, 1500])).astype("i")],
        tuple(np.array([0.001, 0.0017, 0.0032]) * (1 - i * 0.39)),
    )


def haze(frame):
    p = smoke[frame]
    p = p[p[:, 12] > 0]
    m = p[:, :12].reshape(-1, 3, 4)
    centers = project(m[:, :, 3]) / 2
    edges = (
        project(m[:, :, 3, None].transpose(0, 2, 1) + m[:, :, :3].transpose(0, 2, 1))
        / 2
    )
    density = np.zeros((540, 960), "f")
    clouds(
        density,
        centers,
        edges - centers[:, None, :],
        p[:, 12] * np.where(p[:, 13] > 0, 0.9, 0.25),
    )
    t = frame / 48
    flow = cv.remap(warp, X + 98 - 8 * t, Y + 33 + 7 * t, cv.INTER_LINEAR)
    f = cv.remap(
        field, X + 126 - 15 * t + flow * 7, Y + 36 + 9 * t - flow * 6, cv.INTER_LINEAR
    )
    density = cv.remap(density, X + flow * 3, Y + f * 2, cv.INTER_LINEAR)
    return np.clip(density * (0.65 + 0.24 * f + 0.11 * flow), 0, 1.6)


def render(frame):
    light = np.zeros((H, W, 3), "f")
    ambient = np.full((540, 960, 3), 0.019, "f")
    ambient *= np.array([0.61, 0.76, 1], "f")
    for i, c in enumerate(cues):
        u = (frame * 0.5 + 1 - c["start"]) / c["duration"]
        if not 0 < u < 1:
            continue
        paths, r, a, b = tracks[i]
        sparks(light, paths, r, a, b, u, i)
        x, y = paths[0, 0] / 2
        dist = (X - x) ** 2 + (Y - y) ** 2
        illumination = (0.33 if i else 0.15) * (1 - u) ** 3
        ambient += np.exp(-dist / 17000)[:, :, None] * illumination * (a + 0.05)
        if i and u < 0.09:
            dot(light, 2 * x, 2 * y, a + 0.6, 11000 * (1 - u / 0.09) ** 4)
    film = sky + cv.resize(haze(frame)[:, :, None] * ambient, (W, H))
    film += cv.GaussianBlur(light, (5, 5), 0.68)
    small = light
    for scale, gain in [(2, 0.57), (4, 0.43), (8, 0.4), (16, 0.41), (32, 0.42)]:
        small = cv.resize(small, (W // scale, H // scale), interpolation=cv.INTER_AREA)
        film += cv.resize(cv.GaussianBlur(small, (9, 9), 1.8), (W, H)) * gain
    film *= min(1.0, (240 - frame) / 12)
    film = film / (1 + film)
    return cv.cvtColor(np.uint8(255 * cv.pow(film, 1 / 2.2) + 0.5), cv.COLOR_RGB2BGR)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        for n in map(int, sys.argv[1:]):
            img = render(n)
            cv.imwrite(str(out / f"Quartet-{n}.png"), img)
            cv.imwrite(
                str(out / f"test-{n}.jpg"),
                cv.resize(img, (960, 540), interpolation=cv.INTER_AREA),
            )
    else:
        cmd = [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            "1920x1080",
            "-r",
            "48",
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-crf",
            "14",
            "-preset",
            "medium",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out / "Quartet-HD.mp4"),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            for n in range(240):
                proc.stdin.write(render(n).tobytes())
                if n % 24 == 0:
                    print(n, flush=True)
        if proc.returncode:
            raise RuntimeError("Encoding failed")
