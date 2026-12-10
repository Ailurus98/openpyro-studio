"""Shared three-shot camera animation and optional native Blender harbor set."""

import math
from random import Random

BEAT = 60 / 93
DURATION = 26


def shot(t):
    """Return camera position, target height and focal length in 1920px image space."""
    if t < 12 * BEAT:
        a = -0.28 + 0.047 * t
        dist = 30.6 - 0.56 * t
        height = 2.65 + 0.20 * t
        aim = 5.9 + 0.12 * t
        focal = 1790
    elif t < 24 * BEAT:
        v = (t - 12 * BEAT) / (12 * BEAT)
        a = 0.56 - 1.02 * v
        dist = 16.8 - 3.6 * math.sin(v * math.pi)
        height = 8.9 + 3.7 * v
        aim = 7.7
        focal = 1110
    else:
        v = min(1, (t - 24 * BEAT) / (DURATION - 24 * BEAT))
        a = 0.28 - 0.53 * v
        dist = 24 + 7 * v
        height = 3.8 - 1.55 * v
        aim = 6.7 - 0.9 * v
        focal = 1580 + 209 * v
    return (math.sin(a) * dist, -math.cos(a) * dist, height), aim, focal


def animate(scene):
    from mathutils import Vector

    camera = scene.camera
    fps = scene.render.fps
    end = DURATION * fps
    frames = set(range(1, end + 1, max(1, fps // 4))) | {end}
    for beat in (12, 24):
        cut = math.ceil(beat * BEAT * fps)
        frames.update((cut, cut + 1))
    for frame in sorted(frames):
        xyz, aim, focal = shot((frame - 1) / fps)
        camera.location = xyz
        camera.rotation_euler = (
            (Vector((0, 0, aim)) - camera.location).to_track_quat("-Z", "Y").to_euler()
        )
        camera.data.lens = camera.data.sensor_width * focal / 1920
        camera.keyframe_insert(data_path="location", frame=frame)
        camera.keyframe_insert(data_path="rotation_euler", frame=frame)
        camera.data.keyframe_insert(data_path="lens", frame=frame)


def stage(scene, enabled):
    """Make the set once. Keep user edits while changing camera presets."""
    existing = [o for o in scene.objects if o.get("openpyro_harbor")]
    if enabled and not existing:
        build(scene)
    for o in existing:
        o.hide_render = o.hide_viewport = not enabled


def build(scene):
    import bpy

    rng = Random(745)

    def material(name, color, glow=0):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        m.diffuse_color = (*color, 1)
        shader = m.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Base Color"].default_value = (*color, 1)
        shader.inputs["Emission Color"].default_value = (*color, 1)
        shader.inputs["Emission Strength"].default_value = glow
        return m

    def link(name, verts, faces, materials, ids):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(verts, [], faces)
        for m in materials:
            mesh.materials.append(m)
        mesh.polygons.foreach_set("material_index", ids)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        obj["openpyro_harbor"] = True
        scene.collection.objects.link(obj)
        return obj

    water = material("Midnight water", (0.021, 0.043, 0.078))
    nodes = water.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    shader.inputs["Metallic"].default_value = 0.85
    shader.inputs["Roughness"].default_value = 0.095
    tex = nodes.new("ShaderNodeTexCoord")
    scale = nodes.new("ShaderNodeVectorMath")
    scale.operation = "MULTIPLY"
    scale.inputs[1].default_value = (0.85, 5.6, 1)
    noise = nodes.new("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    noise.inputs["W"].driver_add("default_value").driver.expression = "frame*0.009"
    noise.inputs["Scale"].default_value = 1.8
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.21
    bump.inputs["Distance"].default_value = 0.047
    connect = water.node_tree.links.new
    connect(tex.outputs["Object"], scale.inputs[0])
    connect(scale.outputs[0], noise.inputs["Vector"])
    connect(noise.outputs["Fac"], bump.inputs["Height"])
    connect(bump.outputs["Normal"], shader.inputs["Normal"])
    for i, node in enumerate((tex, scale, noise, bump)):
        node.location = (-1120 + 240 * i, 180)
    link(
        "Tidal water",
        [(-130, -60, 0), (130, -60, 0), (130, 23, 0), (-130, 23, 0)],
        [(0, 1, 2, 3)],
        [water],
        [0],
    )

    mats = [
        material("Blue slate", (0.006, 0.011, 0.022), 0.35),
        material("Distant towers", (0.011, 0.021, 0.04), 0.48),
        material("Warm windows", (1, 0.55, 0.19), 2.2),
        material("Blue windows", (0.37, 0.67, 1), 1.25),
        material("Cable lights", (1, 0.62, 0.23), 4.5),
        material("Red marker", (1, 0.015, 0.003), 4),
    ]
    verts, faces, ids = [], [], []

    def quad(p, q, r, s, index):
        n = len(verts)
        verts.extend((p, q, r, s))
        faces.append((n, n + 1, n + 2, n + 3))
        ids.append(index)

    def panel(x, y, z, w, h, index):
        quad((x, y, z), (x + w, y, z), (x + w, y, z + h), (x, y, z + h), index)

    def box(x, y, z, w, d, h, index):
        panel(x, y, z, w, h, index)
        for a in (x, x + w):
            quad((a, y, z), (a, y + d, z), (a, y + d, z + h), (a, y, z + h), index)
        quad(
            (x, y, z + h),
            (x + w, y, z + h),
            (x + w, y + d, z + h),
            (x, y + d, z + h),
            index,
        )

    for layer in range(3):
        x = -106
        while x < 106:
            w = rng.uniform(0.5, 2.1)
            y = 44 - 10 * layer + rng.uniform(-0.65, 0.65)
            h = rng.uniform(0.45, 2.85) * (1.7, 1, 0.51)[layer]
            if rng.random() < 0.07:
                h *= 1.6
            box(x, y, -0.2, w, 1, h + 0.2, int(layer == 0))
            hue = rng.choice((2, 3))
            for a in range(1, int(w / 0.115)):
                for b in range(1, int(h / 0.14)):
                    if rng.random() < 0.18:
                        panel(x + a * 0.115, y - 0.006, b * 0.14, 0.038, 0.049, hue)
            if rng.random() < 0.18:
                panel(x + w / 2, y, h, 0.044, 0.055, 5)
            x += w + rng.uniform(0.015, 0.26)
    box(-110, 21, -0.15, 220, 40, 0.2, 0)
    link("Harbor • skyline", verts, faces, mats, ids)
    verts, faces, ids = [], [], []
    box(-55, 13, 0.65, 110, 0.36, 0.12, 0)
    for x in (-8.8, 8.8):
        for dx in (-0.11, 0.11):
            box(x + dx, 12.92, 0, 0.074, 0.39, 3, 0)
            panel(x + dx, 12.91, 0.12, 0.017, 2.85, 2)
            panel(x + dx, 12.91, 3, 0.036, 0.045, 5)

    def cable(x):
        return 0.92 + 1.83 * (min(abs(abs(x) - 8.8), 8.8) / 8.8 - 1) ** 2

    for i in range(-640, 640):
        x = i * 0.08
        a, b = cable(x), cable(x + 0.08)
        quad(
            (x, 12.9, a),
            (x + 0.08, 12.9, b),
            (x + 0.08, 12.9, b + 0.013),
            (x, 12.9, a + 0.013),
            4,
        )
        if i % 7 == 0:
            panel(x, 12.97, 0.765, 0.009, a - 0.765, 2)
        if i % 3 == 0:
            panel(x, 12.96, 0.778, 0.032, 0.021, 3)
    link("Harbor • suspension bridge", verts, faces, mats, ids)
