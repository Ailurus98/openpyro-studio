"""Time-local secondary strokes. Shared between Geometry Nodes and film.

See docs/spark-transport.md for the hierarchy and curl field references.
All times and positions are in cue space. No render state or sequential cache.
"""

from typing import NamedTuple

import numpy as np

from . import native, particles, physics, simulation, transport
from .paths import FANS, strokes
from .transport import curl as curl  # noqa: PLC0414 - re-export for existing callers
from .transport import mass_fraction, relax, wind_field

# Per-family emission budget, residual lifetime, fraction of continuous light.
PROFILES = {
    "Brocade Rain": (132, 0.28, 0.55),
    "Brocade Crown": (106, 0.24, 0.57),
    "Peony": (12, 0.078, 0.32),
    "Dahlia": (17, 0.11, 0.26),
    "Pistil": (21, 0.13, 0.30),
    "Chrysanthemum": (134, 0.19, 0.15),
    "Spider": (148, 0.22, 0.52),
    "Palm": (120, 0.23, 0.38),
    "Willow": (456, 0.34, 0.11),
    "Kamuro": (145, 0.29, 0.12),
    "Nishiki Kamuro": (128, 0.31, 0.09),
}
KNOTS = 6
_GRAIN_MASSES = mass_fraction((np.arange(1, KNOTS) - 0.5) / (KNOTS - 1))


class Fragments(NamedTuple):
    points: np.ndarray
    energy: np.ndarray
    heat: np.ndarray
    release: np.ndarray
    duration: np.ndarray
    radius: np.ndarray
    tail: np.ndarray


def mesh_buffers(paths, fragments, ascent=False):
    """Pack the primary and detached curves directly into Blender's flat buffers."""
    count = len(paths)
    samples = len(paths[0].points) if count else 65
    first = count * samples
    grains = len(fragments.points) if fragments is not None else 0
    total = first + grains * KNOTS
    verts = np.empty((total, 3), dtype="f")
    edges = np.empty((total - count - grains, 2), dtype=np.int32)
    attrs = {
        key: np.empty(total, dtype="f")
        for key in ("spark_age", "spark_energy", "spark_heat", "spark_radius",
                    "cooling", "release", "burn_span")
    }

    def connect(dst, start, curves, knots):
        # Omit the last point of every curve as an edge origin.
        starts = start + np.arange(curves, dtype=np.int32)[:, None] * knots
        dst[:, 0].reshape(curves, knots - 1)[:] = starts + np.arange(knots - 1, dtype=np.int32)
        np.add(dst[:, 0], 1, out=dst[:, 1])

    split = first - count
    if count:
        verts[:first].reshape(count, samples, 3)[:] = [p.points for p in paths]
        connect(edges[:split], 0, count, samples)
        primary = {key: buf[:first].reshape(count, samples) for key, buf in attrs.items()}
        gain = 3.9 if fragments is not None else (4.8 if ascent else 2.7)
        # Narrow the primary when the fragments carry the residual light.
        width = np.asarray([p.width for p in paths])[:, None]
        heat = np.asarray([p.heat for p in paths])
        primary["spark_age"][:] = np.arange(samples) / (samples - 1)
        primary["spark_energy"][:] = gain * np.asarray([p.energy for p in paths])
        primary["spark_heat"][:] = heat
        primary["spark_radius"][:] = width * (0.52 if fragments is not None else 1) * (1 - 0.36 * heat)
        primary["cooling"][:] = np.asarray([p.tail for p in paths])[:, None]
        primary["release"].fill(0)
        primary["burn_span"].fill(1)
    if grains:
        f = fragments
        n = KNOTS
        verts[first:] = f.points.reshape(-1, 3)
        connect(edges[split:], first, grains, n)
        child = {key: buf[first:].reshape(grains, n) for key, buf in attrs.items()}
        child["release"][:] = f.release[:, None]
        child["burn_span"][:] = f.duration[:, None]
        child["cooling"][:] = f.tail[:, None]
        child["spark_heat"][:] = f.heat
        child["spark_age"][:] = f.release[:, None] + f.duration[:, None] * np.linspace(0, 1, n)
        np.multiply(f.energy, 19.5, out=child["spark_energy"])
        np.multiply(f.radius[:, None] * 0.80, 1 - 0.36 * f.heat, out=child["spark_radius"])
    return verts, edges, attrs


def generate(c, paths, density, turbulence, wind, seconds, variation=1.0):
    """Sample parent histories at irregular release times, then integrate offspring.

    A fixed candidate stream per primary keeps lower detail levels nested.
    Each row of the result is a short curve with its own start and duration.
    """
    if not density:
        return None
    kind = c["kind"]
    if kind in PROFILES:
        rate, persistence, _ = PROFILES[kind]
    elif kind in FANS or kind in ("Comet", "Fountain"):
        rate, persistence = 96, 0.20
    elif kind in particles.CASCADES or kind == "Waterfall Shell":
        rate, persistence = 82, 0.26
    else:
        rate, persistence = 29, 0.115
    cfg = physics.options(kind)
    density *= cfg["fragmentation"]
    parents = [p for p in paths if not p.birth]
    rng = np.random.default_rng([c["seed"], 0xB10550])
    count = len(parents)
    # Keep groups of hot and quiet spokes. Thin by a fixed priority per sample.
    priority = rng.random((count, rate))
    chance = rng.uniform(0.26, 1.0, (count, 1))
    i, j = np.nonzero(priority < density * chance)
    limit = physics.allowance(kind)
    if rate > cfg["per_parent"]:
        keep = (
            np.argsort(np.argsort(priority, axis=1), axis=1)[i, j] < cfg["per_parent"]
        )
        i, j = i[keep], j[keep]
    if not limit:
        return None
    # Keep a reserve of candidates for unlit or extinguished parents.
    if len(i) > 2 * limit + 64:
        keep = np.argsort(priority[i, j])[: 2 * limit + 64]
        i, j = i[keep], j[keep]
    if len(i) == 0:
        return None

    # Index into full batches so changing density never moves surviving embers.
    def draw():
        return rng.random((count, rate))[i, j]

    # Spend part of the existing budget on short clusters near burnout.
    # Draw the cluster time once per parent, with a small offset per grain.
    age = 0.028 + 0.94 * draw()
    breakup = rng.uniform(0.69, 0.91, count)
    cinder = (
        draw() < (0.72 if kind in ("Crackling", "Crackle Cloud") else 0.16) * variation
    ) & (rng.random(count)[i] < 0.58)
    age[cinder] = breakup[i[cinder]] + 0.065 * (age[cinder] - 0.5)
    # Stratify the dense wake while retaining irregular clusters at burnout.
    if kind in ("Willow", "Chrysanthemum", "Palm", "Brocade Crown"):
        age[~cinder] = (0.012 + 0.973 * (j + draw()) / rate)[~cinder]
    release = age * np.array([p.life for p in parents])[i]
    q = release * 64
    k = q.astype(int)
    f = q - k
    coords = np.asarray([p.points for p in parents])
    lum = np.asarray([p.energy for p in parents])
    a = coords[i, k]
    step = coords[i, k + 1] - a
    origin = a + f[:, None] * step
    gain = lum[i, k] * (1 - f) + lum[i, k + 1] * f
    radius = 0.28 + 0.60 * draw() ** 1.7
    radius[cinder] *= 0.74
    duration = np.minimum(
        1 - release,
        cfg["spark_life"] * persistence * (0.38 + 0.95 * draw()) * (0.59 + radius),
    )
    duration[cinder] *= 0.55
    if kind in ("Willow", "Kamuro", "Nishiki Kamuro", "Brocade Rain"):
        long = priority[i, j] < 0.028
        duration[long] = np.minimum(
            1 + cfg["tail"] / seconds - release[long],
            duration[long] * (1 + cfg["residual"]),
        )
    # The same flow field bends nearby fragments together before dispersion.
    scale = min(0.95, seconds / max(c["size"], 0.5))
    epoch = (c["start"] - 1) * seconds / (c["duration"] - 1)
    inherit = 0.06 + 0.32 * draw()
    if kind in ("Chrysanthemum", "Willow", "Palm", "Brocade Crown"):
        inherit += 0.36 * radius
    velocity = step * (64 * inherit)[:, None]
    scatter = np.stack([draw() + draw() - 1 for _ in range(3)], axis=1)
    velocity += scatter * (0.065 + 0.37 * draw()[:, None])
    velocity[cinder] += scatter[cinder] * 0.74
    u = np.linspace(0.0, 1.0, KNOTS)
    drag = (21 + 38 * draw()) * (0.51 / radius) ** variation

    def flight(origin, velocity, drag, release, duration):
        if native.grains is not None and KNOTS == 6 and 0 < len(origin) <= 2_000_000:
            return native.fly(
                origin, velocity, drag, release, duration, c, seconds, epoch,
                wind, turbulence, scale, physics.options(), transport.MODES, _GRAIN_MASSES,
            )
        pos = origin * c["size"] + np.array([c[x] for x in "xyz"])
        points = np.empty((len(origin), KNOTS, 3))
        points[:, 0] = origin
        dt = duration[:, None] / (KNOTS - 1)
        for knot in range(1, KNOTS):
            # Light fragments transfer momentum much faster than the hot parent.
            xyz = pos + (points[:, knot - 1] - origin) * c["size"]
            air = (
                wind_field(
                    xyz,
                    epoch + (release + duration * u[knot - 1]) * seconds,
                    wind,
                    turbulence,
                )
                * scale
            )
            v0 = velocity.copy()
            velocity[:, 2] -= dt[:, 0] * 1.35 * c["gravity"]
            velocity = relax(
                velocity,
                air,
                drag[:, None] / mass_fraction((knot - 0.5) / (KNOTS - 1)),
                dt,
            )
            velocity[:, 2] -= dt[:, 0] * 1.35 * c["gravity"]
            points[:, knot] = points[:, knot - 1] + dt * 0.5 * (v0 + velocity)
        return points

    points = flight(origin, velocity, drag, release, duration)
    # Short flare, independent delayed glints and a dim cooling tail.
    peak = (0.02 + 0.71 * draw() ** 3) * gain**0.69 * radius**1.4
    if kind in ("Willow", "Nishiki Kamuro", "Kamuro"):
        # Keep a bank of fine gold glitter visible during the descent.
        peak *= 1.45 + 2.35 * age**2
    peak[cinder] *= 3.6
    glint = np.exp(-(((u - 0.78 * draw()[:, None]) / 0.16) ** 2))
    energy = (
        peak[:, None]
        * (1 - u) ** 1.38
        * (0.64 + glint * (0.15 + draw()[:, None] * 3.4))
    )
    heat = 0.37 + 0.63 * (1 - (1 - u) ** 1.7) + 0.08 * (draw()[:, None] - 0.5) * (1 - u)
    tail = np.minimum(0.43, (0.006 + 0.009 * draw()) / duration)
    keep = peak > 0.001
    if not np.any(keep):
        return None
    if keep.sum() > limit:
        live = np.flatnonzero(keep)
        take = live[np.argsort(priority[i, j][live])[:limit]]
        keep[:] = False
        keep[take] = True
    # Reuse selected slots for third-generation grains. A donor must rank
    # ahead of its children so lowering density never orphans a branch.
    daughters = np.zeros(len(i), dtype=bool)
    if kind in (
        "Willow",
        "Chrysanthemum",
        "Palm",
        "Brocade Crown",
        "Kamuro",
        "Nishiki Kamuro",
        "Crackling",
        "Crackle Cloud",
    ):
        slots = np.full(priority.shape, -1, dtype=int)
        slots[i[keep], j[keep]] = np.flatnonzero(keep)
        leader = j - j % 4
        donor = slots[i, leader]
        daughters = (
            keep
            & (donor >= 0)
            & (priority[i, leader] < priority[i, j])
            & (radius[donor] > 0.48)
            & (duration[donor] > 0.05)
            & (j > 0)
            & (j < rate - 1)
        )
        src = donor[daughters]
        if len(src):
            # Branch from the donor's actual second knot, with inherited
            # momentum and a short fan of cooler, high-drag microembers.
            h = 2 / (KNOTS - 1)
            v = (points[src, 2] - points[src, 1]) / (duration[src, None] * h / 2)
            v = 0.72 * v + scatter[daughters] * 0.63
            release[daughters] = release[src] + h * duration[src]
            duration[daughters] = duration[src] * (0.18 + 0.32 * radius[daughters])
            radius[daughters] = radius[src] * 0.59
            points[daughters] = flight(
                points[src, 2],
                v,
                1.9 * drag[src],
                release[daughters],
                duration[daughters],
            )
            energy[daughters] = energy[src, 2, None] * 0.29 * (1 - u) ** 2
            heat[daughters] = heat[src, 2, None] + (1 - heat[src, 2, None]) * u
            tail[daughters] = np.minimum(0.43, 0.006 / duration[daughters])
            np.multiply.at(energy[:, 3:], src, 0.83)
    # Each star has a finite reserve. Spent material reduces subsequent burn.
    loss = np.zeros_like(lum)
    # Unlit candidates carry no material away.
    direct = keep & ~daughters
    np.add.at(loss, (i[direct], k[direct] + 1), 0.004 * radius[direct] ** 3)
    loss = np.minimum(0.24, loss.cumsum(axis=1))
    for parent, depleted in zip(parents, loss):
        parent.energy[:] = np.asarray(parent.energy) * (1 - depleted)
    physics.spend(int(keep.sum()))
    return Fragments(
        *(
            np.ascontiguousarray(x[keep], dtype=np.float32)
            for x in (points, energy, heat, release, duration, radius, tail)
        )
    )


def branches(c, guides, variation, turbulence, wind, seconds, cfg, epoch):
    """One carrier per group. Equal-mass kicks sum to zero at each break."""
    kind = c["kind"]
    n = len(guides)
    rng = np.random.default_rng([c["seed"], 131])
    if kind == "Crossette":
        group = np.arange(n) // 2
        nominal = 0.39
    else:
        idx = particles.BREAKS.index(kind)
        group = np.arange(n) % (8, 22, 5, 10, 15)[idx]
        nominal = (0.30, 0.37, 0.22, 0.33, 0.42)[idx]
    count = group.max() + 1

    def means(a):
        sums = np.zeros((count, 3))
        np.add.at(sums, group, a)
        return sums / np.bincount(group)[:, None]

    target = means(guides[:, -1])
    target[:, 2] += 0.28
    # The preset supplies branch bearings, never post-break coordinates.
    axis = guides[:, -1] - means(guides[:, -1])[group]
    axis /= np.maximum(1e-6, np.linalg.norm(axis, axis=1, keepdims=True))
    axis -= means(axis)[group]
    speed = 1.75 if kind == "Crossette" else (2.5, 1.5, 3.2, 1.35, 1.1)[idx]
    split = nominal + variation * rng.uniform(-0.056, 0.056, count)
    delay = np.minimum(0.05, rng.random(count) * cfg["delay"] / seconds)
    source = rng.uniform(-0.013, 0.013, (count, 3)) * variation
    launch = (
        target
        * 5.1
        * (1 + cfg["speed_spread"] * variation * rng.uniform(-1, 1, (count, 1)))
    )
    return (
        transport.solve(
            launch[group],
            np.full(n, 1.85 * c["drag"]),
            np.full(n, 2.75 * c["gravity"]),
            np.ones(n),
            [c[k] for k in "xyz"],
            c["size"],
            seconds,
            wind,
            turbulence,
            onset=delay[group],
            source=source[group],
            epoch=epoch,
            steps=cfg["steps"],
            split=split[group],
            impulse=axis * speed * cfg["separation"],
        ),
        split[group],
        delay[group],
    )


def guided(c, variation, turbulence, wind, seconds):
    """Retain authored turns and outlines, then let their grains separate."""
    kind = c["kind"]
    outline = kind in particles.SHAPES + particles.RINGS + ("Ring", "Ghost Ring")
    fan = kind in FANS
    jets = fan or kind in ("Fountain", "Comet")
    seed = c["seed"]
    t = np.linspace(0, 1, 65)
    center = np.array([c[k] for k in "xyz"])
    cfg = physics.options(kind)
    epoch = (c["start"] - 1) * seconds / (c["duration"] - 1)
    split = kind in particles.BREAKS or kind == "Crossette"
    ballistic = (
        outline
        and kind != "Corkscrew"
        or kind
        in (
            "Fountain",
            "Comet",
            "Strobe",
            "Glitter",
            "Crackling",
            "Ghost Shell",
            "Double Ghost",
            "Fireflies",
        )
        or kind in particles.CASCADES
    )
    # Ballistic cues only need a launch bearing. Cascades use an early
    # sample before gravity bends the path. Split carriers use the endpoint.
    sample = 2 if kind in particles.CASCADES else -1 if ballistic or split else None
    guides = np.asarray(list(strokes(
        kind, seed, c["gravity"], c["drag"], sample_index=sample,
    )))
    points = np.arange(guides.shape[1])
    if split:
        tracks, separation, delays = branches(
            c, guides, variation, turbulence, wind, seconds, cfg, epoch
        )
    if ballistic:
        rnd = np.random.default_rng([seed, 987])
        n = len(guides)
        jitter = rnd.uniform(-1, 1, (n, 9)) * variation
        target = guides[:, -1].copy()
        cascade = kind in particles.CASCADES
        if cascade:
            # Recover initial launch bearings before the guide's gravity term.
            target /= np.maximum(1e-6, np.linalg.norm(target, axis=1, keepdims=True))
        angle = np.arctan2(target[:, 2], target[:, 0])
        sector = np.sin(3 * angle + seed) * variation
        target *= (1 + cfg["radius_spread"] * jitter[:, 0] + cfg["regional"] * sector)[
            :, None
        ]
        target[:, 1] += cfg["thickness"] * jitter[:, 1]
        if outline:
            twist = cfg["spin"] * variation * (1 + 0.55 * sector)
            x, z = target[:, 0].copy(), target[:, 2].copy()
            target[:, 0] = x * np.cos(twist) - z * np.sin(twist)
            target[:, 2] = z * np.cos(twist) + x * np.sin(twist)
        target[:, 0] += 0.019 * target[:, 2] * jitter[:, 2]
        delays = np.minimum(0.06, cfg["delay"] * (0.5 + 0.5 * jitter[:, 3]) / seconds)
        if kind == "Fountain":
            delays = 0.69 * rnd.random(n) ** 1.3
        impulse = (6.2 if outline else 3.8) * (1 + cfg["speed_spread"] * jitter[:, 4])
        resistance = (
            (2.55 if outline else 1.75)
            * c["drag"]
            / (1 + cfg["mass_spread"] * jitter[:, 5] * (0.52 if outline else 1))
        )
        if kind == "Saturn":
            resistance[1::2] *= 1.18
        if cascade:
            impulse *= 1.26
            resistance *= 0.85
        g = (1.8 if outline else 7.5 if cascade else 5.7 if jets else 3.2) * c[
            "gravity"
        ]
        tracks = transport.solve(
            target * impulse[:, None],
            resistance,
            np.full(n, g),
            np.ones(n),
            center,
            c["size"],
            seconds,
            wind,
            turbulence,
            onset=delays,
            source=0.013 * jitter[:, 6:],
            epoch=epoch,
            steps=cfg["steps"],
            carry=not jets,
        )
    noise_time = np.linspace(0, 1, 19)
    ignition = np.clip(t * 55, 0, 1)
    for i, guide in enumerate(guides):
        rng = simulation.stream(seed, 33000 + i)
        phase = rng.uniform(0, np.pi * 2)
        width = 1 + variation * rng.uniform(-0.39, 0.42)
        life = min(
            1,
            (0.83 + variation * cfg["life_spread"] * rng.uniform(-1.09, 0.77))
            * c["ember_life"],
        )
        # Keep a short recognition window before gravity breaks the outline.
        # Saturn's inner shell loses speed sooner than the inclined outer ring.
        rate = 1.6 if jets else 2.15
        if outline:
            rate = 3.6 if kind == "Saturn" and i % 2 else 2.65
            life *= min(1, 2.15 / min(seconds, 3.0))
        rate *= 1 + variation * rng.uniform(-0.10, 0.12)
        if ballistic or split:
            # Preserve the seed stream used by older cached guides, without
            # interpolating a second path that would be discarded.
            for _ in range(5 if outline else 3):
                rng.random()
        else:
            q = 1 - (1 - t) ** rate
            xyz = np.column_stack(
                [np.interp(q * points[-1], points, v) for v in guide.T]
            )
            if outline:
                xyz *= 1 + variation * rng.uniform(-0.036, 0.036)
                xyz[:, 1] += q * variation * rng.uniform(-0.056, 0.056)
            # Air, gravity and residual momentum take over progressively. Sample
            # the common curl field in world coordinates, including on a seek.
            drift = np.maximum(0, t * min(seconds, 3.0) - (0.53 if outline else 0.18))
            drift = np.minimum(1.9, drift)
            field = wind_field(
                xyz * c["size"] + center, epoch + seconds * t, wind, turbulence
            )
            field += variation * np.array([rng.uniform(-0.33, 0.33) for _ in range(3)])
            xyz += field * (drift**1.45 / max(2, c["size"] * width))[:, None]
            if outline:
                xyz[:, 2] -= 0.22 * c["gravity"] * drift**2 / width
            if kind in particles.SWARMS:
                xyz[:, 0] += variation * t * 0.12 * np.sin(phase + q * 19 + 6 * t**2)
        if ballistic or split:
            xyz = tracks[i]
            if outline and rng.random() < cfg["missing"] * variation * (
                1 + 0.65 * sector[i]
            ):
                life *= 0.16
            if kind == "Fountain":
                life = min(1.0, delays[i] + 0.52 * life)
        start = delays[i] if ballistic or split else 0
        age = np.maximum(0, t - start) / max(0.001, life - start)
        gain = width**1.7 * (1 + variation * rng.uniform(-0.41, 0.48))
        if fan:
            gain *= 3.5 if i % 13 == 0 else 0.17
        light = gain * np.clip((1 - age) * 4, 0, 1) ** 1.55
        noise = np.interp(t, noise_time, [rng.uniform(-1, 1) for _ in range(19)])
        light *= 1 + variation * cfg["burn_spread"] * noise
        if split:
            # Preserve a single visible carrier until the branches separate.
            lead = (
                i % 2 == 0
                if kind == "Crossette"
                else i < (8, 22, 5, 10, 15)[particles.BREAKS.index(kind)]
            )
            if not lead:
                light *= np.clip((t - separation[i]) * 64, 0, 1)
        elif kind in particles.PRESETS:
            light *= particles.emission_gain(kind, i * 37.89 + seed * 0.73, t)
        if kind in ("Strobe", "Glitter", "Crackling"):
            light *= 0.018 + 3.1 * np.maximum(0, noise + 0.15) ** 2
        light *= ignition * np.exp(-0.62 * age)
        if ballistic or split:
            light *= np.clip((t - start) * seconds / cfg["ignition"], 0, 1)
        tail = (0.065 if jets else 0.023) * (1 + variation * rng.uniform(-0.4, 0.36))
        yield simulation.Stroke(xyz, light, np.clip(age**1.6, 0, 1), width, tail, life)


def _trails(c, variation, turbulence, density, wind=0.0, fps=48):
    """Preserve each guide while shifting light from solid lines to sparks."""
    seconds = (c["duration"] - 1) / fps
    if c["kind"] not in PROFILES:
        paths = list(guided(c, variation, turbulence, wind, seconds))
        return paths, generate(c, paths, density, turbulence, wind, seconds, variation)
    paths = list(
        simulation.animate(
            c["kind"],
            c["seed"],
            c["gravity"],
            c["drag"],
            c["ember_life"],
            variation,
            turbulence,
            center=tuple(c[k] for k in "xyz"),
            size=c["size"],
            seconds=seconds,
            wind=wind,
            epoch=(c["start"] - 1) / fps,
            physical=True,
        )
    )
    # In layout mode there is no secondary population to carry the wake.
    # Keep the full authored primary history instead of shortening it twice.
    if not density or not physics.options(c["kind"])["fragmentation"]:
        return paths, None
    _, _, line = PROFILES[c["kind"]]
    # Changing a positive budget must never change the paths that survive.
    main = [p for p in paths if not p.birth]
    t = np.arange(65) / 64
    swept = np.asarray([p.points for p in main])
    noise_time = np.linspace(0, 1, 23)
    burn_spread = physics.options(c["kind"])["burn_spread"]
    ignition = 1 - 0.88 * np.exp(-t * 19)
    result = []
    for index, p in enumerate(main):
        rng = simulation.stream(c["seed"], 120000 + index)
        stop = rng.uniform(0.55, 1.0) if rng.random() < 0.43 else 1.0
        stop = 1 - (1 - stop) * variation
        life = p.life * stop
        # Variable ignition and rapid early falloff. Small guide fragments
        # can go dark before their downstream spark clusters.
        # The integrator and combustion already share one activation time.
        a = t / life
        fade = np.clip((1 - a) / 0.16, 0, 1)
        flicker = np.interp(t, noise_time, [rng.random() for _ in range(23)])
        modulation = 1 + variation * (flicker - 0.5) * 3.4 * burn_spread
        light = np.array(p.energy) * np.maximum(0.0, modulation) * fade**1.3
        # Limit the combined light of overlapping spokes around ignition.
        light *= 0.68 + 0.86 * np.exp(-a * 4)
        light *= ignition
        heat = np.maximum(p.heat, np.clip((a - 0.09) / 0.88, 0, 1))
        tail = p.tail * (line * (0.63 + 1.46 * rng.random()))
        result.append(simulation.Stroke(swept[index], light, heat, p.width, tail, life))
    return result, generate(c, result, density, turbulence, wind, seconds, variation)


def spectrum(color):
    # depletion exponent, transition onset, transition width
    import colorsys

    h, s, v = colorsys.rgb_to_hsv(*(int(color[j : j + 2], 16) / 255 for j in (1, 3, 5)))
    if s < 0.16:
        return (0.74, 0.28, 0.62) if v > 0.94 else (0.87, 0.36, 0.56)
    h *= 360
    if h < 16 or h >= 339:
        return (1.14, 0.44, 0.4)
    if h < 34:
        return (1.18, 0.19, 0.65)
    if h < 68:
        return (1.32, 0.12, 0.8)
    if h < 174:
        return (0.89, 0.49, 0.32)
    if h < 255:
        return (0.81, 0.53, 0.29)
    return (0.95, 0.42, 0.41)


def trails(c, variation, turbulence, density, wind=0.0, fps=48):
    paths, dust = _trails(c, variation, turbulence, density, wind, fps)
    exponent, onset, span = spectrum(c["color"])
    time = np.linspace(0, 1, 65)
    rng = np.random.default_rng([c["seed"], 733])
    shifts = rng.uniform(-0.085, 0.085, len(paths)) * variation
    if not paths:
        return paths, dust
    life = np.array([p.life for p in paths])
    age = np.minimum(1, time / life[:, None])
    mix = np.clip((age - onset - shifts[:, None]) / span, 0, 1)
    heat = mix * mix * (3 - 2 * mix)
    reserve = 1 - age**exponent
    energy = np.asarray([p.energy for p in paths]) * (0.52 + 0.48 * reserve**0.45)
    result = [p._replace(heat=h, energy=e) for p, h, e in zip(paths, heat, energy)]
    return result, dust
