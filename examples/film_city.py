"""Waterfront geometry, sky and water response for the CPU film pass."""

import cv2 as cv
import numpy as np
from numba import njit
from openpyro import skyline, optics

W, H = 1920, 1080


def camera(t, p):
    xyz, aim, f = optics.waterfront(t)
    if p["lens_mm"] and p["view_mode"] == "Photographic":
        f = p["lens_mm"] * W / 36
    eye = np.array(xyz)
    forward = np.array([0, 0, aim]) - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 0, 1])
    right /= np.linalg.norm(right)
    return eye, np.stack([right, np.cross(forward, right), forward]), f


def project(pts, cam):
    eye, axis, f = cam
    q = (np.asarray(pts) - eye) @ axis.T
    return q[..., :2] * (f / q[..., 2:3].clip(0.1)) + [960, 540]


def texture(rng, h, w, base):
    img = np.zeros((h, w), "f")
    for k in range(7):
        img += (
            cv.resize(
                rng.normal(size=(base * 2**k, base * 2 ** (k + 1))).astype("f"),
                (w, h),
                interpolation=cv.INTER_CUBIC,
            )
            * 0.66**k
        )
    return img


@njit(cache=True)
def dots(img, xy, colors):
    for k in range(len(xy)):
        x, y = xy[k]
        if x < 0 or x >= 1918 or y < 0 or y >= 1078:
            continue
        i, j = int(x), int(y)
        for col in range(3):
            c = colors[k, col]
            for b in range(2):
                for a in range(2):
                    img[j + b, i + a, col] += (
                        (1 - abs(x - i - a)) * (1 - abs(y - j - b)) * c
                    )


def prepare():
    rng = np.random.default_rng(901)
    buildings = []
    for layer, y, sections, glass, office, antenna, windows in skyline.blocks():
        x, _, w, h = sections[0]
        if abs(x) > 55:
            continue
        faces = []
        for xx, z, ww, hh in sections:
            faces.append(
                [(xx, y, z), (xx + ww, y, z), (xx + ww, y, z + hh), (xx, y, z + hh)]
            )
        points = []
        colors = []
        for px, pz, ww, hh, hue, power in windows:
            base = np.array([1, 0.64, 0.29] if hue == 2 else [0.45, 0.71, 1.0])
            points.extend(((px, y, pz), (px + ww * 0.52, y, pz)))
            colors.extend([base * power**2 * (1.08 + 0.48 * office)] * 2)
        if antenna:
            top = sections[-1][1] + sections[-1][3]
            faces.append(
                [
                    (x + w * 0.48, y, top),
                    (x + w * 0.51, y, top),
                    (x + w * 0.51, y, top + antenna),
                    (x + w * 0.48, y, top + antenna),
                ]
            )
            points.append((x + w * 0.5, y, top + antenna))
            colors.append([1.8, 0.024, 0.011])
        buildings.append(
            (
                layer,
                glass,
                np.array(faces),
                np.asarray(points).reshape(-1, 3),
                np.asarray(colors).reshape(-1, 3),
                rng.uniform(0.71, 1.23),
            )
        )
    return buildings


BUILDINGS = prepare()
rng = np.random.default_rng(180)
CLOUDS = texture(rng, 470, 860, 4)
WAVES = texture(rng, 460, 900, 6)
STARS = rng.uniform([-680, 1550, 10], [680, 1550, 650], (1550, 3))
MAG = rng.uniform(0.05, 1.0, (len(STARS), 1)) ** 6 * np.array([0.19, 0.22, 0.26])
BANK = rng.uniform([-48, 19, 0.08], [48, 22, 0.21], (1850, 3))
LAMPS = (
    rng.choice([[1, 0.59, 0.19], [0.5, 0.74, 1], [0.95, 0.38, 0.14]], len(BANK))
    * rng.random((len(BANK), 1)) ** 3
    * 2.1
)


def scene(t, cam, p, lights, dst=None):
    haze = optics.haze(p)
    sy, sx = np.mgrid[:360, :640].astype("f")
    low = np.clip((sy / 260), 0, 1)[:, :, None]
    field = cv.remap(
        CLOUDS, sx + 75 - 2.5 * t * p["wind"], sy + 42 - 0.4 * t, cv.INTER_LINEAR
    )
    pollution = p["sky_glow"] * (0.5 + 0.5 * haze)
    sky = np.array([0.00046, 0.0012, 0.0034], "f") + low**3 * np.array(
        [
            0.009 + 0.025 * pollution,
            0.014 + 0.023 * pollution,
            0.026 + 0.015 * pollution,
        ],
        "f",
    )
    sky *= np.clip(1 + 0.065 * field[:, :, None], 0.6, 1.32)
    flash = np.zeros((1, 640, 3), "f")
    for x, y, z, r, g, b, _ in lights:
        cx = project([x, y, z], cam)[0] / 3
        flash[0] += np.exp(-(((sx[0] - cx) / 85) ** 2))[:, None] * np.array([r, g, b])
    sky += (
        p["cloud_cover"]
        * np.clip(field[:, :, None] - 0.4, 0, 2)
        * (0.003 + 0.0013 * flash)
    )
    img = cv.resize(sky, (W, H), dst=dst)
    dots(
        img,
        project(STARS, cam),
        MAG * (1 - p["sky_glow"]) ** 3 / (1 + haze + flash.max()),
    )
    # Flash response is a local radiance, not a global exposure shift.
    flash = cv.resize(flash, (W, 1))[0]
    aerial = cam[0][2]
    if aerial > 2.7:
        ground = project(
            [(-100, 19, 0), (100, 19, 0), (100, 49, 0), (-100, 49, 0)], cam
        )
        cv.fillConvexPoly(img, np.int32(ground), (0.0017, 0.0024, 0.0046))
        for j in range(5):
            road = BANK.copy()
            road[:, 1] += 4.9 * j
            dots(img, project(road, cam), LAMPS * 0.19)
    for layer, glass, faces, pts, colors, shade in BUILDINGS:
        polys = project(faces, cam)
        x = int(polys[0, 0, 0])
        if x < -160 or x >= W:
            continue
        base = np.array(
            [[0.0033, 0.005, 0.009], [0.0016, 0.0025, 0.0043], [0.0009, 0.0016, 0.003]]
        )[layer]
        tone = base * (1 + glass * 0.52) * shade * (0.67 + 0.34 * haze)
        tone += flash[max(0, x)] * (0.00053 + 0.00044 * glass + 0.00024 * layer)
        if aerial > 2.7:
            for face in faces:
                roof = face[[2, 3, 3, 2]].copy()
                roof[2:, 1] += 1.1
                cv.fillConvexPoly(img, np.int32(project(roof, cam)), tuple(tone * 1.85))
        for poly in polys:
            cv.fillConvexPoly(img, np.int32(poly), tuple(tone))
        if glass:
            a, b = np.int32(polys[0, [1, 2]])
            cv.line(img, tuple(a), tuple(b), tuple(tone * 1.9), 1)
        dots(img, project(pts, cam), colors * np.exp(-0.31 * haze * (2 - layer)))
    dots(img, project(BANK, cam), LAMPS)

    def line(pts, col, w=1):
        cv.polylines(
            img, [np.int32(project(pts, cam) * 16)], False, col, w, cv.LINE_AA, 4
        )

    def markers(pts, color):
        dots(img, project(pts, cam), np.tile(color, (len(pts), 1)))

    # Quay wall and the water between the far bank and the bridge.
    bank = project(
        [(-68, 19, 0.02), (68, 19, 0.02), (68, 12.7, -0.12), (-68, 12.7, -0.12)], cam
    )
    cv.fillConvexPoly(img, np.int32(bank), (0.0013, 0.0028, 0.0057))
    for side in (12.99, 12.62):
        cable = [(x, side, skyline.cable(x)) for x in np.arange(-38, 38, 0.07)]
        line(cable, (0.015, 0.016, 0.024), 2)
        line(cable, (0.18, 0.11, 0.054))
        markers(cable[::6], [3.7, 2.11, 0.72])
    for x in np.arange(-32, 32, 0.43):
        line([(x, 12.7, 0.74), (x, 12.7, skyline.cable(x))], (0.015, 0.019, 0.027))
    for x in (-8.8, 8.8):
        hot = flash[min(W - 1, max(0, int(project([x, 13, 2], cam)[0])))]
        steel = np.array([0.006, 0.006, 0.008]) + hot * 0.0024
        for dx in (-0.135, 0.135):
            line([(x + dx, 13, 0), (x + dx, 13, 2.97)], tuple(steel), 5)
            line(
                [(x + dx, 12.93, 0.14), (x + dx, 12.93, 2.97)],
                tuple(steel * 2 + 0.011),
                1,
            )
            markers([(x + dx, 13, 3.02)], [3.5, 0.045, 0.004])
        for z in (0.24, 0.92, 2.1, 2.67):
            line([(x - 0.18, 13, z), (x + 0.18, 13, z)], tuple(steel), 3)
        line([(x - 0.22, 13, 0.09), (x + 0.22, 13, 0.09)], (0.004, 0.005, 0.006), 7)
    for x in np.arange(-37, 37, 1):
        col = flash[min(W - 1, max(0, int(project([x, 13, 0.75], cam)[0])))]
        line(
            [(x, 13, 0.69), (x + 1, 13, 0.69)],
            tuple(col * 0.003 + [0.002, 0.0024, 0.004]),
            5,
        )
    line([(-40, 13, 0.81), (40, 13, 0.81)], (0.032, 0.029, 0.026))
    line([(-40, 13, 0.62), (40, 13, 0.62)], (0.004, 0.004, 0.005), 2)
    deck = [(x, 12.65, 0.79) for x in np.arange(-33, 33, 0.19)]
    markers(deck, [1.3, 0.74, 0.27])
    markers(deck[::4], [5.1, 2.84, 0.8])
    return img


def pontoons(img, cam, lights):
    if cam[0][1] >= 0:
        return
    for x in skyline.STATIONS:
        strength = sum(
            r / (5 + (x - xx) ** 2 + z * z) for xx, y, z, r, g, b, _ in lights
        )
        pts = project(
            [
                (x - 0.53, 0, 0),
                (x + 0.53, 0, 0),
                (x + 0.43, 0, 0.17),
                (x - 0.43, 0, 0.17),
            ],
            cam,
        )
        cv.fillConvexPoly(img, np.int32(pts), (0.0015, 0.002, 0.0028))
        cv.line(
            img,
            tuple(np.int32(pts[2])),
            tuple(np.int32(pts[3])),
            (
                0.014 + 0.022 * strength,
                0.013 + 0.014 * strength,
                0.013 + 0.008 * strength,
            ),
            2,
        )
        dots(img, pts[2:], np.array([[1.6, 0.13, 0.025], [0.19, 0.48, 0.8]]))


# Angular radiance atlas. Its vertical range is independent of the film gate.
# The mirrored emitter height gives the elevation to a flat water reflection.
BINS = 96


@njit(cache=True)
def radiance(atlas, cam, x, y, z, r, g, b, flux):
    eye, axes, f = cam
    if z <= 0 or flux <= 0:
        return
    dx, dy = x - eye[0], y - eye[1]
    forward = dy * axes[0, 0] - dx * axes[0, 1]
    if forward <= 0.1:
        return
    col = 960 + f * (dx * axes[0, 0] + dy * axes[0, 1]) / forward
    if not 0 <= col < W - 1:
        return
    d = np.hypot(dx, dy)
    h = np.arctan2(z + eye[2], d) * (BINS - 1) * 2 / np.pi
    j, k = int(h), int(col)
    power = flux * 900 / (64 + d * d + (eye[2] + z) ** 2)
    for iy in range(2):
        for ix in range(2):
            w = power * (1 - abs(h - j - iy)) * (1 - abs(col - k - ix))
            atlas[j + iy, k + ix, 0] += r * w
            atlas[j + iy, k + ix, 1] += g * w
            atlas[j + iy, k + ix, 2] += b * w


def glimmer(atlas, u, vz, f, pitch, yaw, rough, fresnel, a, b, c):
    # Preintegrate the GGX slope distribution over elevation. A second
    # roughness band covers broken water, interpolated by the local waves.
    angles = np.linspace(0, np.pi / 2, BINS, dtype="f")
    slope = np.tan((angles[None, :] - angles[:, None]) * 0.5)
    row = np.arctan2(-vz, np.sqrt(1 + ((u - 960) / f) ** 2)) + pitch * 1.8
    row = np.clip(row * (BINS - 1) * 2 / np.pi, 0, BINS - 1)
    col = u + f * (yaw * 0.46 + 0.0015 * c)
    buffers = []
    for alpha, blur in ((0.095, 3.8), (0.183, 10.0)):
        kernel = (alpha**2 / (alpha**2 + slope**2) ** 2).astype("f")
        kernel /= kernel.sum(axis=1, keepdims=True)
        sky = cv.GaussianBlur(atlas, (0, 1), blur)
        table = cv.gemm(kernel, sky.reshape(BINS, -1), 1, None, 0).reshape(atlas.shape)
        buffers.append(
            cv.remap(table, col.astype("f"), row.astype("f"), cv.INTER_LINEAR)
        )
    blend = np.clip((rough - 0.34) * 1.55, 0, 1)[..., None]
    sparkle = np.clip(0.48 + 0.23 * a + 0.36 * b + 0.26 * c, 0, 1.7) ** 3
    return (buffers[0] * (1 - blend) + buffers[1] * blend) * (fresnel * sparkle * 1.26)[
        ..., None
    ]


def water(img, cam, t, wind, atlas=None):
    eye, axes, f = cam
    shore = project([[-80, 12.9, 0], [80, 12.9, 0]], cam)
    start = max(0, int(shore[:, 1].min()))
    if start >= H:
        return
    v, u = np.mgrid[start:H, :W].astype("f")
    y0 = shore[0, 1] + (u - shore[0, 0]) * (shore[1, 1] - shore[0, 1]) / (
        shore[1, 0] - shore[0, 0]
    )
    # Intersect the view ray with z=0. Sample directional wave slopes in world units.
    eye = eye.astype("f")
    axes = axes.astype("f")
    slope = (v - 540) / f
    vz = axes[2, 2] + slope * axes[1, 2]
    depth = -eye[2] / np.minimum(vz, -0.0001)
    x = eye[0] + depth * (axes[2, 0] + axes[0, 0] * (u - 960) / f + slope * axes[1, 0])
    y = eye[1] + depth * (axes[2, 1] + axes[0, 1] * (u - 960) / f + slope * axes[1, 1])

    def wave(a, b):
        return cv.remap(
            WAVES,
            a.astype("f"),
            b.astype("f"),
            cv.INTER_LINEAR,
            borderMode=cv.BORDER_REFLECT_101,
        )

    a = wave(9 * x + t * 7 * wind, 19 * y + 3 * t)
    b = wave(31 * x - 9 * t, 54 * y + t * 14)
    c = wave(131 * x + t * 24, 163 * y - 21 * t)
    ripples = np.sin(28 * y + x * 2.8 + t * 4.5 + a) + 0.55 * np.sin(
        57 * y - 6 * x - 6.3 * t + b
    )
    rough = np.clip(0.59 + 0.18 * a + 0.08 * b, 0.25, 1.2)
    pitch = (0.011 * a + 0.012 * b + 0.013 * c + 0.011 * ripples) * rough
    yaw = (0.009 * a + 0.008 * b + 0.014 * c) * rough
    # Reflected camera ray with a perturbed normal. A steeper ray samples
    # a higher slice of the reflected scene. Fresnel uses the water IOR.
    grazing = np.clip(-vz + pitch, 0.025, 1)
    fresnel = 0.0204 + 0.9796 * (1 - grazing) ** 5
    row = 540 + f * ((-vz + 2 * pitch) - axes[2, 2]) / axes[1, 2]
    col = u + f * (yaw * 2 * grazing)
    mirror = cv.remap(
        cv.GaussianBlur(img, (7, 7), 1.36),
        col.astype("f"),
        np.minimum(row, y0 - 1).astype("f"),
        cv.INTER_LINEAR,
    )
    low = cv.resize(img[: max(1, start)], (480, 72), interpolation=cv.INTER_AREA)
    bands = cv.resize(cv.GaussianBlur(low, (9, 65), 6, sigmaY=25), (W, H - start))
    sheen = (fresnel * (0.25 + 0.19 * rough))[:, :, None]
    scatter = np.clip((b + c) * 0.23 + 0.3, 0, 1)[:, :, None]
    # Narrow, fragmented glints from deck fixtures near the waterline.
    strip = cv.resize(
        img[max(0, start - 68) : start], (W, 1), interpolation=cv.INTER_AREA
    )
    glints = cv.GaussianBlur(strip, (17, 1), 3.4)
    glints = cv.remap(glints, col.astype("f"), np.zeros_like(u), cv.INTER_LINEAR)
    reflected = (
        mirror * sheen
        + glints * scatter**2 * 0.74
        + bands * scatter**3 * 0.35
        + np.array([0.00028, 0.00072, 0.0016], "f")
    )
    if atlas is not None:
        reflected += glimmer(atlas, u, vz, f, pitch, yaw, rough, fresnel, a, b, c)
    np.copyto(img[start:], reflected, where=(v >= y0)[:, :, None])
