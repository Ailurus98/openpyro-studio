"""Overlapping, frame-addressable Cinema smoke volumes."""

import itertools

import bpy
from mathutils import Vector

from . import compat, physics, smoke, transport


def wake(scene, parent, strip, material, drive, path, length, speed):
    # Trim Curve advances by arc length. Invert its easing for deposition time.
    points = list(map(Vector, path))
    distances = [0.0]
    for a, b in itertools.pairwise(points):
        distances.append(distances[-1] + (b - a).length)
    for i in range(0, len(points) - 1, 8):
        j = min(i + 8, len(points) - 1)
        fraction = distances[(i + j) // 2] / distances[-1]
        birth = 1 - (1 - fraction / (1 + length)) ** (1 / speed)
        attach(
            scene,
            parent,
            strip,
            material,
            drive,
            (points[i] + points[j]) / 2,
            points[j] - points[i],
            birth,
            ((i + j) * 0.5 / (len(points) - 1)) ** 2,
        )


def attach(
    scene,
    parent,
    strip,
    material,
    drive,
    center=None,
    axis=None,
    birth=0,
    wind_factor=0,
    advance=0,
    seed=0,
    ground=False,
    strength=1.0,
):
    mesh = next(
        (
            m
            for m in bpy.data.meshes
            if m.get("openpyro_bounds") and m.materials and m.materials[0] == material
        ),
        None,
    )
    if mesh is None:
        mesh = bpy.data.meshes.new("Smoke bounds")
        mesh.from_pydata(
            [(x, y, z) for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)],
            [],
            [
                (0, 2, 3, 1),
                (4, 5, 7, 6),
                (0, 1, 5, 4),
                (2, 6, 7, 3),
                (0, 4, 6, 2),
                (1, 3, 7, 5),
            ],
        )
        mesh.materials.append(material)
        mesh["openpyro_bounds"] = True
    puff = bpy.data.objects.new("Drifting burst smoke", mesh)
    scene.collection.objects.link(puff)
    puff["openpyro_smoke"] = True
    puff.parent = parent
    puff.color = (0.12, 0.15, 0.21, 1) if axis is not None else (0, 0, 0, 1)
    puff.display_type = "WIRE"
    fps = scene.render.fps
    elapsed = (
        f"(frame-begin+{advance:.4f})"
        if advance
        else f"(frame-begin-{birth:.5f}*(span-1))"
    )
    age = f"max(0,{elapsed}/{fps})"

    # Native volumes use a bounded local sample of the same field as the
    # particles. Keep drivers short, self-contained and bake-free.
    cfg = physics.options()
    push = [""] * 3
    if "openpyro_embers" in parent:
        # Freeze local eddy coefficients at birth, preserving seekable, short
        # Blender expressions. Convert each axis separately for nozzle domains.
        pos = parent.location.copy()
        if center is not None:
            pos += center * parent.scale
        epoch = (
            getattr(strip, compat.START)
            - 1
            + birth * (getattr(strip, compat.DURATION) - 1)
            - advance
        ) / fps
        air = transport.wind_field(
            tuple(pos), epoch, scene["openpyro_wind"], scene["openpyro_turbulence"]
        )
        for i, speed in enumerate(air):
            push[i] = f"+({speed / parent.scale[i]:.5f})*{age}"
    else:
        push[0] = f"+flow*.25*{age}"

    def bind(driver, key, name):
        var = driver.variables.new()
        var.name = name
        var.targets[0].id_type = "SCENE"
        var.targets[0].id = scene
        var.targets[0].data_path = f'["{key}"]'

    def animate(prop, index, expr, setting=None):
        if prop == "location":
            expr += push[index]
        if prop == "scale" and cfg["diffusion"] != 1:
            expr = f"({expr})*{cfg['diffusion'] ** 0.5:.5f}"
        driver = puff.driver_add(prop, index).driver
        if setting:
            var = driver.variables.new()
            var.name = "setting"
            var.targets[0].id_type = "SCENE"
            var.targets[0].id = scene
            var.targets[0].data_path = f'["{setting}"]'
        for name, key in (
            ("linger", "openpyro_linger"),
            ("gust", "openpyro_turbulence"),
            ("flow", "openpyro_wind"),
        ):
            if name in expr:
                bind(driver, key, name)
        drive(driver, scene, strip, expr)
        return driver

    if ground:
        puff.name = "Spreading lift exhaust"
        scale = parent.scale.x
        puff.location = center
        animate("location", 0, f"{center.x}+(setting*.14)*{age}", "smoke_drift")
        animate("location", 2, f"{center.z}+(.12*{age}-.1*(1-exp(-22*{age})))/{scale}")
        for i in (0, 1):
            animate("scale", i, f"(.09+.81*(1-exp(-7*{age}))+.16*{age})/{scale}")
        animate("scale", 2, f"(.085+.2*{age})/{scale}")
        formation = smoke.Formation(0.0, 0.105)
        alpha = f"{formation.driver(age)}*max(0,1-{age}/(.8+linger))**2"
    elif center is None:
        formation = smoke.burst(seed)
        phase = round(parent.location.x * 0.71 + parent.location.z * 0.3, 4)
        animate(
            "location",
            0,
            f"(setting*.14)*{age}+.036*gust*sin({phase}+{age})*{age}",
            "smoke_drift",
        )
        animate("location", 1, f".037*gust*{age}*cos({phase}+1.2*{age})")
        animate("location", 2, f".24*(1-exp(-.71*{age}))+.024*{age}")
        for i, factor in enumerate((0.82, 0.60, 0.48)):
            animate("scale", i, f"{factor}*(.044+.64*(1-exp(-6.8*{age}))+.09*{age})")
        alpha = f"{formation.driver(age)}*max(0,1-max(0,frame-begin-(span-1))/({fps}*linger))**1.55/(1+.35*{age})"
    else:
        formation = smoke.LIFT if advance else smoke.WAKE
        puff.name = "Cooling smoke trail"
        # Adjacent wisps curl at different rates as they expand.
        phase = round(11 * center.x + 7 * center.z, 4)
        animate("location", 1, f"{center.y}+.032*gust*{age}*sin({phase}+2*{age})")
        puff.rotation_euler = axis.to_track_quat("Z", "Y").to_euler()
        puff.location = center
        driver = animate(
            "location",
            0,
            f"{center.x}+wind*{wind_factor}+(setting*.14)*{age}+{round(axis.x * 0.24, 5)}*(1-exp(-3*{age}))",
            "smoke_drift",
        )
        wind = driver.variables.new()
        wind.name = "wind"
        wind.targets[0].id_type = "SCENE"
        wind.targets[0].id = scene
        wind.targets[0].data_path = '["openpyro_wind"]'

        animate(
            "location",
            2,
            f"{center.z}+.084*(1-exp(-1.8*{age}))+(.027+.024*gust*cos({phase}+1.7*{age}))*{age}",
        )
        for i in (0, 1):
            animate("scale", i, f".021+(.048+.009*sin({phase}+{i * 2}+{age}))*{age}")
        animate("scale", 2, f"{axis.length * 0.91}+.044*{age}")
        alpha = f"{formation.driver(age)}*max(0,1-{age}/(.8+linger))**2"
    if cfg["dissipation"] != 1:
        alpha = alpha.replace("linger", f"(linger/{cfg['dissipation']:.5f})")
    animate("color", 3, f"{strength:.5f}*setting*{alpha}", "smoke_density")
    drv = puff.driver_add("hide_render").driver
    var = drv.variables.new()
    var.name = "enabled"
    var.targets[0].id_type = "SCENE"
    var.targets[0].id = scene
    var.targets[0].data_path = '["openpyro_volumes"]'
    bind(drv, "openpyro_linger", "linger")
    expired = f"frame>=begin+(span-1)+{fps}*linger"
    if center is not None:
        expired += f" or {elapsed}>={fps}*(.8+linger)"
    if cfg["dissipation"] != 1:
        expired = expired.replace("linger", f"(linger/{cfg['dissipation']:.5f})")
    drive(
        drv,
        scene,
        strip,
        f"not enabled or {elapsed}<{fps * formation.delay:.5f} or {expired}",
    )
