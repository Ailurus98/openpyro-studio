"""Editable scenery for the festival-stage camera preset."""

import math

import bpy
from mathutils import Vector

TAG = "openpyro_festival"


def set_visible(scene, visible):
    collection = next((c for c in scene.collection.children if c.get(TAG)), None)
    if collection is None:
        if not visible:
            return
        collection = bpy.data.collections.new("OpenPyro • Festival stage")
        collection[TAG] = True
        scene.collection.children.link(collection)
        build(collection)
    custom = scene.get("openpyro_stage_source")
    collection.hide_render = collection.hide_viewport = not visible or bool(custom)
    for obj in scene.objects:
        if obj.get("openpyro_stage_instance"):
            obj.hide_render = obj.hide_viewport = not visible or not custom


def make_material(name, color, emission=0, metallic=0):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    surface = material.node_tree.nodes["Principled BSDF"]
    surface.inputs["Base Color"].default_value = (*color, 1)
    surface.inputs["Emission Color"].default_value = (*color, 1)
    surface.inputs["Emission Strength"].default_value = emission
    surface.inputs["Metallic"].default_value = metallic
    surface.inputs["Roughness"].default_value = 0.31
    return material


def build(collection):
    steel = make_material("Stage • brushed steel", (0.055, 0.076, 0.11), 0.15, 0.7)
    basalt = make_material("Stage • charcoal", (0.025, 0.028, 0.041), 0.19, 0.22)
    floor = make_material("Stage • deck", (0.044, 0.052, 0.071), 0.13, 0.42)
    floor.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.14
    indigo = make_material("Stage • indigo LED", (0.10, 0.09, 1.0), 1.6)
    cyan = make_material("Stage • cyan LED", (0.035, 0.51, 1.0), 2.4)
    orchid = make_material("Stage • magenta LED", (0.88, 0.048, 0.26), 1.8)
    void = make_material("Stage • dark LED", (0.017, 0.023, 0.063), 0.8)

    def mesh(name, points, faces, material):
        data = bpy.data.meshes.new(name)
        data.from_pydata(points, [], faces)
        data.materials.append(material)
        data.update()
        obj = bpy.data.objects.new(name, data)
        collection.objects.link(obj)
        return obj

    def box(name, x, y, z, width, depth, height, material):
        verts = [
            (sx * width / 2, sy * depth / 2, sz * height / 2)
            for sz in (-1, 1)
            for sy in (-1, 1)
            for sx in (-1, 1)
        ]
        faces = [
            (0, 2, 3, 1),
            (4, 5, 7, 6),
            (0, 1, 5, 4),
            (2, 6, 7, 3),
            (0, 4, 6, 2),
            (1, 3, 7, 5),
        ]
        obj = mesh(name, verts, faces, material)
        obj.location = (x, y, z)
        return obj

    def beam(start, end, width=0.08):
        start, end = Vector(start), Vector(end)
        axis = end - start
        obj = box("Truss member", *(start + end) / 2, width, width, axis.length, steel)
        obj.rotation_euler = axis.to_track_quat("Z", "Y").to_euler()

    box("Festival grounds", 0, 6, -0.44, 180, 160, 0.2, basalt)
    box("Performance deck", 0, 2.5, -0.17, 21.4, 10, 0.34, floor)
    box("Riser", 0, 4, 0.26, 7, 2.1, 0.52, basalt)
    box("Riser edge", 0, 2.93, 0.47, 7, 0.05, 0.05, indigo)
    box("Deck fascia light", 0, -2.53, -0.22, 21.35, 0.07, 0.045, cyan)
    box("Rear wall", 0, 6.9, 3.9, 21.4, 0.35, 7.8, basalt)
    box("Stage canopy", 0, 6.8, 8.18, 22.7, 1.3, 0.27, basalt)
    box("LED wall frame", 0, 6.58, 3.87, 13.2, 0.28, 5.8, steel)
    box("LED wall", 0, 6.42, 3.87, 12.9, 0.08, 5.6, void)
    # An abstract wave on the LED wall creates a backdrop for foreground effects.
    for column in range(46):
        x = -6.16 + column * 0.273
        for band in range(3):
            z = 2.34 + band * 1.23 + 0.39 * math.sin(column * 0.29 + band * 1.42)
            length = 0.12 + 0.33 * (0.5 + 0.5 * math.cos(column * 0.23 + band))
            box(
                "LED wall pixel",
                x,
                6.36,
                z,
                0.215,
                0.04,
                length,
                (cyan, indigo, orchid)[band],
            )

    for side in (-1, 1):
        x = side * 10.4
        for dx in (-0.32, 0.32):
            for y in (-1.4, -0.82):
                beam((x + dx, y, 0), (x + dx, y, 8.08), 0.12)
        for z in range(8):
            for y in (-1.4, -0.82):
                beam((x - 0.32, y, z), (x + 0.32, y, z))
                direction = 1 if z % 2 == 0 else -1
                beam((x - direction * 0.32, y, z), (x + direction * 0.32, y, z + 1))
            for dx in (-0.32, 0.32):
                beam((x + dx, -1.4, z), (x + dx, -0.82, z))
        for index in range(7):
            z = 6.9 - index * 0.42
            box("Hanging speaker", side * 8.7, -0.66, z, 1.02, 0.56, 0.38, basalt)
            box("Speaker grille", side * 8.7, -0.956, z, 0.89, 0.018, 0.28, steel)
        box("LED side strip", side * 7.16, 6.39, 3.87, 0.18, 0.065, 5.6, cyan)
        box("LED side strip", side * 7.64, 6.39, 3.87, 0.09, 0.065, 4.6, orchid)

    for z in (7.43, 8.02):
        for y in (-1.4, -0.82):
            beam((-10.72, y, z), (10.72, y, z), 0.12)
    for index in range(26):
        x = -10.4 + index * 0.8
        left_z, right_z = (7.43, 8.02) if index % 2 else (8.02, 7.43)
        beam((x, -1.4, left_z), (x + 0.8, -1.4, right_z))
        beam((x, -1.4, 7.43), (x, -0.82, 7.43))
    for index in range(13):
        x = -9.6 + index * 1.6
        box("Overhead LED fixture", x, -1.14, 7.13, 0.41, 0.41, 0.4, basalt)
        box(
            "Overhead LED panel",
            x,
            -1.36,
            7.11,
            0.28,
            0.035,
            0.24,
            (cyan, indigo, orchid)[index % 3],
        )
    for x, color in ((-7, (0.18, 0.37, 1)), (0, (0.47, 0.26, 1)), (7, (1, 0.18, 0.39))):
        lamp = bpy.data.lights.new("Stage wash", "AREA")
        lamp.energy = 720
        lamp.size = 4
        lamp.color = color
        light = bpy.data.objects.new("Stage wash", lamp)
        light.location = (x, 4.1, 7.8)
        collection.objects.link(light)


VIEWS = {
    "Front of house": ((0, -29, 1.8), (0, 0, 6.75), 31),
    "Side stage": ((18, -13, 4.2), (0, 1, 4.5), 24),
    "Overhead": ((1, -3, 28), (0, 1, 0), 36),
}


def activate(scene, view=None):
    """Switch the active camera without rewriting the artist's transforms or action."""
    if (
        view is None
        and scene.get("openpyro_last_preset") == "Stage View"
        and scene.camera
    ):
        return
    if scene.get("openpyro_last_preset") != "Stage View":
        if scene.camera and not scene.camera.get("openpyro_stage_view"):
            scene["openpyro_return_camera"] = scene.camera
        scene["openpyro_last_preset"] = "Stage View"
    view = view or "Front of house"
    if view == "Camera":
        camera = scene.get("openpyro_return_camera")
        if not camera or camera.name not in scene.objects:
            raise ValueError("Choose a show camera first")
    else:
        if scene.camera and not scene.camera.get("openpyro_stage_view"):
            scene["openpyro_return_camera"] = scene.camera
        camera = next(
            (o for o in scene.objects if o.get("openpyro_stage_view") == view), None
        )
        if camera is None:
            location, target, lens = VIEWS[view]
            camera = bpy.data.objects.new(view, bpy.data.cameras.new(view))
            camera["openpyro_stage_view"] = view
            scene.collection.objects.link(camera)
            camera.location = location
            camera.rotation_euler = (
                (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
            )
            camera.data.lens = lens
    scene.camera = camera


def choose_set(scene, source):
    if source and (
        source.get(TAG)
        or any(
            o.get("openpyro_id") or o.get("openpyro_stage_instance")
            for o in source.all_objects
        )
    ):
        raise ValueError(
            "Pick a scenery collection without OpenPyro cues or stage instances"
        )
    instance = next(
        (o for o in scene.objects if o.get("openpyro_stage_instance")), None
    )
    if source and source not in scene.collection.children_recursive:
        if not instance:
            instance = bpy.data.objects.new("Custom stage", None)
            instance["openpyro_stage_instance"] = True
            scene.collection.objects.link(instance)
        instance.instance_type = "COLLECTION"
        instance.instance_collection = source
    elif instance:
        bpy.data.objects.remove(instance, do_unlink=True)
    if source:
        scene["openpyro_stage_source"] = source
    elif "openpyro_stage_source" in scene:
        del scene["openpyro_stage_source"]
    set_visible(scene, True)
