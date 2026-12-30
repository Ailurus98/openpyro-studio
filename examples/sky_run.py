"""Sky Run. Run with Blender -b --factory-startup -P examples/sky_run.py."""

import json
import math
import os
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from openpyro import model

out = root / "dist"
stem = "Sky-Run-Combustion"
fps = 30
rows = [
    ("Flame Burst", "Gold Fan", "Flame Column"),
    ("Fountain", "Ring", "Silver Arches"),
    ("Comet", "Peony", "Palm"),
    ("Glitter", "Saturn", "Strobe"),
    ("Crossette", "Double Halo", "Crackling"),
    ("Ghost Shell", "Ghost Ring", "Double Ghost"),
    ("Fireflies", "Firefly Spiral", "Bee Swarm"),
    ("Serpents", "Atom", "Corkscrew"),
    ("Spinners", "Orbitals", "Dragon Tails"),
    ("Falling Leaves", "Butterfly", "Bouquet"),
    ("Cluster Pearls", "Pixel Heart", "Split Stars"),
    ("Pixel Star", None, "Lotus"),
    ("Silver Cascade", "Spider", "Weeping Palm"),
    ("Horse Tail", "Dahlia", "Waterfall Shell"),
    ("Brocade Rain", "Chrysanthemum", "Nishiki Kamuro"),
    ("Multi Break", "Pistil", "Crackle Cloud"),
    ("Kamuro", "Willow", "Brocade Crown"),
]
palette = [
    ("#ffb342", "#ff4708"),
    ("#38ffeb", "#008cff"),
    ("#ff3278", "#ff853a"),
    ("#fff7bf", "#ff9528"),
    ("#9982ff", "#19dcff"),
    ("#fff6f1", "#a7caff"),
]


def route(t):
    """Dolly along the valley. Keep the placements independent of the banking."""
    return np.array(
        (
            2.8 * math.sin(0.73 * t) + 0.8 * math.sin(1.31 * t),
            -54 + 5.55 * t + 0.76 * math.sin(1.2 * t),
            2.58
            + 4.45 * (1 - math.exp(-((t / 3.4) ** 2)))
            + 1.35 * math.sin(0.88 * t)
            + 0.84 * max(0, t - 16),
        )
    )


def project():
    p = model.project("Sky Run | Combustion", fps)
    p.update(
        quality="Cinema",
        view_mode="Photographic",
        smoke_density=1.45,
        afterglow=8.4,
        wind=0.26,
        smoke_drift=0.28,
        turbulence=0.83,
        ember_density=0.87,
        shutter=0.32,
        glow=0.135,
        minimum_end=761,
        physics={
            "steps": 384,
            "delay": 0.047,
            "regional": 0.085,
            "thickness": 0.09,
            "families": {"Willow": {"per_parent": 456, "per_effect": 80000}},
        },
    )
    for i, row in enumerate(rows):
        t = 0.25 + i * 1.22
        for j, kind in enumerate(row):
            if kind is None:
                continue
            side = j - 1
            ground = i == 0 or kind in ("Fountain", "Silver Arches", "Comet")
            x, y, z = route(t + 1.72 + 0.27 * math.sin(i * 1.71))
            start = round((t + side * (0.18 + 0.10 * math.sin(i * 2.2))) * fps)
            a, b = palette[
                ([0, 3, 0] if i == 0 else [(i + 2) % 6, (i + 1) % 6, (i + 2) % 6])[j]
            ]
            size = 4.85 if ground else (3.15 if side else 3.74)
            duration = 77
            if i == 0:
                x, y, z = 1.65 + 3.15 * side, -43.3 + abs(side) * 0.28, 0
                start = (2, 10, 8)[j]
                duration = (36, 59, 42)[j]
                size = (4.55, 4.95, 5.0)[j]
            else:
                x += 4.9 * side + 1.25 * math.sin(i * 1.6)
                y += abs(side) * 0.86 + side * 1.05 * math.sin(0.73 * i)
                z += abs(side) * 0.45
                if ground:
                    z = 0 if kind != "Silver Arches" else z - 2
            if i >= 14:
                a, b = palette[([0, 3, 0] if i != 15 else [2, 5, 2])[j]]
                size = 4.35 if side else 4.75
                duration = 90
                if i == 14:
                    # Give the white break a dark beat before the flanking gold.
                    if not side:
                        a, b = "#fffaf0", "#ff9c42"
                        x, y, z = route(t + 1.93)
                        z += 0.5
                    else:
                        start = round((t + 0.46 + side * 0.16) * fps)
                if i == 16:
                    x, y, z = route(21.63)
                    x += side * 5.05
                    z -= 1.2
                    if not side:
                        duration = p["minimum_end"] - start + 1
                        a, b, size = "#ffe496", "#d24509", 5.65
            p["cues"].append(
                model.cue(
                    kind,
                    start,
                    track=1 + i % 4 * 3 + j,
                    x=float(x),
                    y=float(y),
                    z=float(z),
                    size=size,
                    duration=duration,
                    width=1.04 if kind == "Flame Burst" else 0.85,
                    color=a,
                    end_color=b,
                    seed=110 + i * 7 + j,
                    group=f"Pass {i + 1:02}",
                )
            )
            p["cues"][-1]["id"] = f"{i * 3 + j + 1:032x}"
    assert {c["kind"] for c in p["cues"]} == set(model.KINDS) - {"Smiley"}
    return model.validate(p)


def camera(t, show):
    """Camera axes are right, down, forward. Both renderers use the same pose."""
    u = t if t < 19.1 else 19.1 + 1.14 * (1 - math.exp(-(t - 19.1) / 1.14))
    eye = route(u)
    opening = math.exp(-((u / 1.52) ** 4))
    eye[0] += (1 - opening) * (1.32 * math.sin(1.23 * u) - 0.87 * math.sin(0.54 * u))
    eye[2] -= 1.45 * math.exp(-(((u - 16.95) / 1.46) ** 2))
    aim = route(u + 1.72)
    aim[2] += 0.24
    aim = aim * (1 - opening) + np.array((1.65, -43.3, 2.56)) * opening
    finish = math.exp(-(((u - 20.36) / 0.98) ** 2))
    aim = aim * (1 - finish) + (route(21.63) - (0, 0, 1.45)) * finish
    roll = (1 - opening) * (0.19 * math.sin(0.73 * u) + 0.092 * math.sin(1.29 * u))
    for c in show["cues"]:
        age = t - (c["start"] - 1) / fps
        if 0 < age < 0.30 and c["z"] > 2:
            roll += 0.0045 * math.exp(-age * 16) * math.sin(age * 91)
    forward = aim - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, (0, 0, 1))
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    a, b = math.cos(roll), math.sin(roll)
    axes = np.array((a * right - b * down, a * down + b * right, forward))
    return eye, axes, 1920 * (16 - 0.7 * opening + 1.45 * finish) / 36


def save_scene():
    import bpy
    from mathutils import Matrix

    from examples.sky_sound import soundtrack
    from openpyro import service

    out.mkdir(exist_ok=True)
    p = project()
    audio = out / (stem + ".wav")
    soundtrack(p, p["minimum_end"], audio)
    p["audio"] = audio.name
    with ZipFile(out / (stem + ".opyro"), "w", ZIP_DEFLATED) as f:
        f.writestr("project.json", json.dumps(p, indent=2))
        f.write(audio, "audio/" + audio.name)
    previous = os.environ.get("OPENPYRO_EXCHANGE")
    try:
        os.environ["OPENPYRO_EXCHANGE"] = str(out)
        service.new_scene(p)
    finally:
        if previous is None:
            os.environ.pop("OPENPYRO_EXCHANGE")
        else:
            os.environ["OPENPYRO_EXCHANGE"] = previous
    s = bpy.context.scene
    bpy.ops.file.pack_all()
    assert service.packed_sound() and s.frame_end == p["minimum_end"]
    s.render.resolution_x, s.render.resolution_y = 1920, 1080
    s.render.resolution_percentage = 100
    s.view_settings.view_transform = "AgX"
    cam = s.camera.copy()
    cam.data = cam.data.copy()
    cam.animation_data_clear()
    cam.data.animation_data_clear()
    del cam["openpyro_camera"]
    s.collection.objects.link(cam)
    s.camera = cam
    cam.name = "Sky Run | FPV"
    cam.data.clip_start = 0.04
    cam.rotation_mode = "QUATERNION"
    for n in range(1, s.frame_end + 1):
        eye, (right, down, forward), focal = camera((n - 1) / fps, p)
        cam.location = eye
        cam.rotation_quaternion = (
            Matrix((right, -down, -forward)).transposed().to_quaternion()
        )
        cam.data.lens = focal * 36 / 1920
        cam.data.keyframe_insert(data_path="lens", frame=n)
        for key in ("location", "rotation_quaternion"):
            cam.keyframe_insert(data_path=key, frame=n)
    # A rough reflective surface catches the cue lamps underneath the flight.
    mesh = bpy.data.meshes.new("Valley floor")
    mesh.from_pydata(
        [(-90, -80, -0.03), (90, -80, -0.03), (90, 120, -0.03), (-90, 120, -0.03)],
        [],
        [(0, 1, 2, 3)],
    )
    s.collection.objects.link(bpy.data.objects.new(mesh.name, mesh))
    floor = bpy.data.materials.new("Wet slate")
    floor.use_nodes = True
    shader = floor.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (0.065, 0.067, 0.075, 1)
    shader.inputs["Roughness"].default_value = 0.34
    # Perturb the reflection with a fine ripple normal. No animated image maps.
    nodes, link = floor.node_tree.nodes, floor.node_tree.links.new
    tex = nodes.new("ShaderNodeTexNoise")
    tex.noise_dimensions = "4D"
    tex.inputs["Scale"].default_value = 6
    tex.inputs["W"].driver_add("default_value").driver.expression = "frame*0.014"
    link(nodes.new("ShaderNodeTexCoord").outputs["Object"], tex.inputs["Vector"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.055
    link(tex.outputs["Fac"], bump.inputs["Height"])
    link(bump.outputs["Normal"], shader.inputs["Normal"])
    mesh.materials.append(floor)
    s.frame_set(21)
    bpy.context.view_layer.update()
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.region_3d.view_perspective = "CAMERA"
            view.overlay.show_overlays = False
            view.shading.color_type = "MATERIAL"
            view.shading.light = "FLAT"
    bpy.ops.wm.save_as_mainfile(filepath=str(out / (stem + ".blend")), compress=True)


if __name__ == "__main__":
    save_scene()
