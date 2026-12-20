"""Shared three-shot camera animation and optional native Blender harbor set."""

import math
from . import optics, skyline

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


def animate(scene, waterfront=False, lens=0):
    from mathutils import Vector

    camera = scene.camera
    fps = scene.render.fps
    end = scene.frame_end if waterfront else DURATION * fps
    frames = set(range(1, end + 1, max(1, fps // 4))) | {end}
    for beat in () if waterfront else (12, 24):
        cut = math.ceil(beat * BEAT * fps)
        frames.update((cut, cut + 1))
    for frame in sorted(frames):
        xyz, aim, focal = (optics.waterfront if waterfront else shot)((frame - 1) / fps)
        camera.location = xyz
        camera.rotation_euler = (
            (Vector((0, 0, aim)) - camera.location).to_track_quat("-Z", "Y").to_euler()
        )
        camera.data.lens = lens or camera.data.sensor_width * focal / 1920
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
    # Dielectric water. Let Cycles evaluate angle-dependent reflection and
    # use two moving slope fields to break up the distant specular highlights.
    shader.inputs["IOR"].default_value = 1.333
    shader.inputs["Base Color"].default_value = (0.002, 0.005, 0.009, 1)
    shader.inputs["Roughness"].default_value = 0.115
    tex = nodes.new("ShaderNodeTexCoord")
    connect = water.node_tree.links.new
    previous = None
    for row, (scales, speed, strength, distance) in enumerate(
        [((0.64, 2.7, 1), 0.24, 0.34, 0.062), ((4.8, 8.7, 1), 0.63, 0.24, 0.019)]
    ):
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "MULTIPLY"
        scale.inputs[1].default_value = scales
        connect(tex.outputs["Object"], scale.inputs[0])
        move = nodes.new("ShaderNodeVectorMath")
        move.operation = "ADD"
        connect(scale.outputs[0], move.inputs[0])
        drv = move.inputs[1].driver_add("default_value", 0).driver
        var = drv.variables.new()
        var.name = "wind"
        var.targets[0].id_type = "SCENE"
        var.targets[0].id = scene
        var.targets[0].data_path = '["openpyro_wind"]'
        drv.expression = f"-wind*frame*{speed / scene.render.fps}"
        noise = nodes.new("ShaderNodeTexNoise")
        noise.noise_dimensions = "4D"
        noise.inputs["Scale"].default_value = 1.4
        noise.inputs["Detail"].default_value = 2.0
        noise.inputs["W"].driver_add(
            "default_value"
        ).driver.expression = f"frame*{speed / scene.render.fps}"
        connect(move.outputs[0], noise.inputs["Vector"])
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = strength
        bump.inputs["Distance"].default_value = distance
        if previous:
            connect(previous.outputs[0], bump.inputs["Normal"])
        connect(noise.outputs["Fac"], bump.inputs["Height"])
        if not row:
            rough = nodes.new("ShaderNodeMapRange")
            rough.inputs["To Min"].default_value = 0.103
            rough.inputs["To Max"].default_value = 0.355
            connect(noise.outputs["Fac"], rough.inputs[0])
            connect(rough.outputs[0], shader.inputs["Roughness"])
            rough.location = (-430, 630)
        previous = bump
        for j, node in enumerate((scale, move, noise, bump)):
            node.location = (-1220 + 230 * j, 210 - row * 535)
    tex.location = (-1480, 140)
    connect(previous.outputs[0], shader.inputs["Normal"])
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
        material("Cool glazing", (0.018, 0.029, 0.045), 0.12),
        material("Bridge steel", (0.048, 0.048, 0.057), 0.085),
        material("Cable metal", (0.19, 0.13, 0.082), 0.24),
    ]
    glass = mats[6].node_tree.nodes.get("Principled BSDF")
    glass.inputs["Roughness"].default_value = 0.19
    glass.inputs["Metallic"].default_value = 0.5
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

    for layer, y, sections, glass, office, antenna, windows in skyline.blocks():
        x, _, w, h = sections[0]
        for xx, z, ww, hh in sections:
            box(xx, y, z, ww, 1, hh, 6 if glass else int(layer == 0))
        for px, pz, ww, hh, hue, power in windows:
            panel(px, y - 0.006, pz, ww * (0.48 + 0.52 * power), hh, hue)
        if antenna:
            top = sections[-1][1] + sections[-1][3]
            box(x + w * 0.49, y, top, 0.022, 0.022, antenna, 7)
            panel(x + w * 0.49, y - 0.006, top + antenna, 0.028, 0.038, 5)
        if not office and layer == 1:
            for level in range(1, int(h / 0.34)):
                box(x + 0.06, y - 0.032, level * 0.34, w - 0.12, 0.04, 0.023, 7)
    box(-110, 21, -0.15, 220, 40, 0.2, 0)
    link("Harbor • skyline", verts, faces, mats, ids)
    verts, faces, ids = [], [], []
    box(-55, 13, 0.61, 110, 0.36, 0.15, 7)
    box(-55, 12.94, 0.81, 110, 0.014, 0.015, 8)
    for x in (-8.8, 8.8):
        box(x - 0.3, 12.74, 0, 0.6, 0.82, 0.22, 7)
        for dx in (-0.15, 0.15):
            box(x + dx - 0.045, 12.92, 0, 0.09, 0.39, 3, 7)
            panel(x + dx - 0.014, 12.91, 3, 0.028, 0.045, 5)
        for z in (0.94, 2.07, 2.64):
            box(x - 0.17, 12.91, z, 0.34, 0.34, 0.057, 7)
    for i in range(-640, 640):
        x = i * 0.08
        a, b = skyline.cable(x), skyline.cable(x + 0.08)
        for y in (12.9, 13.4):
            quad(
                (x, y, a),
                (x + 0.08, y, b),
                (x + 0.08, y, b + 0.023),
                (x, y, a + 0.023),
                8,
            )
        if i % 6 == 0:
            panel(x, 12.97, 0.76, 0.009, a - 0.76, 7)
            panel(x, 12.89, a, 0.028, 0.03, 4)
            box(x, 12.93, 0.76, 0.013, 0.013, 0.065, 7)
        if i % 3 == 0:
            panel(x, 12.91, 0.77, 0.035, 0.024, 4)
    for x in skyline.STATIONS:
        box(x - 0.53, -0.15, 0, 1.06, 0.46, 0.18, 7)
        panel(x - 0.51, -0.16, 0.13, 0.035, 0.032, 5)
        panel(x + 0.48, -0.16, 0.13, 0.035, 0.032, 3)
    link("Harbor • suspension bridge", verts, faces, mats, ids)
