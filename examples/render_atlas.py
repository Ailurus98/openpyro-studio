"""Full HD CPU pass. Run ember_atlas.py in Blender first, then this with Python."""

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
from PIL import Image, ImageDraw, ImageFont

out = root / "dist"
with ZipFile(root / "examples" / "Ember Atlas.opyro") as archive:
    cues = json.loads(archive.read("project.json"))["cues"]
cache = out / "atlas"
cam = np.load(cache / "camera.npy")
W, H = 1920, 1080
cv.setNumThreads(4)
rng = np.random.default_rng(245)


def project(p):
    clip = p @ cam[:, :3].T + cam[:, 3]
    return (clip[..., :2] / clip[..., 3:4] * [1, -1] + 1) * [960, 540]


def color(s):
    return np.array([int(s[i : i + 2], 16) / 255 for i in (1, 3, 5)]) ** 2.3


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


def haze(frame, p):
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


colors = np.array([[color(c["color"]), color(c["end_color"])] for c in cues])


@njit(cache=True)
def paint(buf, pts, xy, colors):
    for i in range(len(pts)):
        age, gain, v, idx = pts[i, 3:]
        x, y = xy[i]
        a, b = colors[int(idx)]
        if 5 <= idx < 10 or 20 <= idx < 25:
            white = np.array([1.0, 0.81, 0.46])
            col = (
                a + (white - a) * age / 0.58
                if age < 0.58
                else white + (b - white) * (age - 0.58) / 0.42
            )
        else:
            col = a + (b - a) * age
        if v > 0.9999:
            dot(buf, x, y, col + 0.055, gain * 5.5)
        if i == 0 or v <= pts[i - 1, 5]:
            continue
        ox, oy = xy[i - 1]
        dx, dy = x - ox, y - oy
        d = math.sqrt(dx * dx + dy * dy)
        count = 1 + int(1.6 * d)
        for j in range(count):
            t = j / count
            frac = pts[i - 1, 5] * (1 - t) + v * t
            power = (gain * t + pts[i - 1, 4] * (1 - t)) * (0.095 + frac**3 * 1.45)
            dot(buf, ox + dx * t, oy + dy * t, col, power * d / count)


def label(n):
    img = Image.new("RGBA", (W, H))
    draw = ImageDraw.Draw(img)

    def text(x, y, s, size, fill, anchor="lm"):
        font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", size)
        draw.text((x, y), s, font=font, anchor=anchor, fill=fill)

    gold = "#ffbe69"
    text(78, 75, "OPENPYRO", 34, "white")
    text(302, 77, "0.7   /   EMBER ATLAS", 24, gold)
    text(1840, 77, "BLENDER    /    30 NEW EFFECTS", 22, "#c8d6e8", "rm")
    if n < 10:
        for k in range(3):
            x = 365 + k * 595
            text(x, 955, cues[n * 3 + k]["kind"], 36, "white", "mm")
            text(x, 1006, f"{n * 3 + k + 1:02}   /   30", 19, gold, "mm")
    else:
        text(960, 970, "FINALE    /    NINE LAYERED CUES", 30, gold, "mm")
    return np.asarray(img)


labels = [label(i) for i in range(11)]


def render(frame):
    data = np.load(cache / f"{frame}.npz")
    points = data["points"]
    light = np.zeros((H, W, 3), "f")
    paint(light, points, project(points[:, :3]), colors)
    ambient = np.full((540, 960, 3), 0.017, "f")
    ambient *= np.array([0.61, 0.76, 1], "f")
    for i, c in enumerate(cues):
        u = (frame - c["start"]) / c["duration"]
        if not 0 < u < 1:
            continue
        x, y = project(np.array([c["x"], c["y"], c["z"]])) / 2
        dist = (X - x) ** 2 + (Y - y) ** 2
        ambient += (
            np.exp(-dist / 12000)[:, :, None]
            * 0.27
            * (1 - u) ** 3
            * (colors[i, 0] + 0.05)
        )
    film = sky + cv.resize(haze(frame, data["fog"])[:, :, None] * ambient, (W, H))
    film += cv.GaussianBlur(light, (5, 5), 0.68)
    small = light
    for scale, gain in [(2, 0.57), (4, 0.43), (8, 0.4), (16, 0.41), (32, 0.42)]:
        small = cv.resize(small, (W // scale, H // scale), interpolation=cv.INTER_AREA)
        film += cv.resize(cv.GaussianBlur(small, (9, 9), 1.8), (W, H)) * gain
    film *= min(1.0, (1109 - frame) / 14)
    film = film / (1 + film)
    rgb = np.uint8(255 * cv.pow(film, 1 / 2.2) + 0.5)
    overlay = labels[min(10, (frame - 1) // 96)]
    for section in (slice(35, 110), slice(920, 1040)):
        a = overlay[section, :, 3:4] / 255.0
        rgb[section] = rgb[section] * (1 - a) + a * overlay[section, :, :3]
    return cv.cvtColor(rgb, cv.COLOR_RGB2BGR)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        for n in map(int, sys.argv[1:]):
            img = render(n)
            cv.imwrite(str(out / f"Atlas-{n}.png"), img)
            cv.imwrite(
                str(out / f"atlas-{n}.jpg"),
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
            str(out / "Ember-Atlas.mp4"),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            for n in range(1, 1109):
                proc.stdin.write(render(n).tobytes())
                if n % 24 == 0:
                    print(n, flush=True)
        if proc.returncode:
            raise RuntimeError("Encoding failed")
