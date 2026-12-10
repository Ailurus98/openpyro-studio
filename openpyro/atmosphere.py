"""Overlapping, frame-addressable Cinema smoke volumes."""

import bpy


def attach(scene, parent, strip, material, drive):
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
    puff = bpy.data.objects.new("Drifting burst smoke", mesh)
    scene.collection.objects.link(puff)
    puff["openpyro_smoke"] = True
    puff.parent = parent
    puff.display_type = "WIRE"
    fps = scene.render.fps
    age = f"max(0,(frame-begin)/{fps})"

    def animate(prop, index, expr, setting=None):
        driver = puff.driver_add(prop, index).driver
        if setting:
            var = driver.variables.new()
            var.name = "setting"
            var.targets[0].id_type = "SCENE"
            var.targets[0].id = scene
            var.targets[0].data_path = f'["{setting}"]'
        drive(driver, scene, strip, expr)

    animate("location", 0, f"setting*{age}*.33", "smoke_drift")
    animate("location", 2, f".08*{age}")
    for i, factor in enumerate((0.82, 0.60, 0.48)):
        animate("scale", i, f"{factor}*(.18+min(3,{age})*.71)")
    animate(
        "color",
        3,
        f"setting*min(1,{age}*5)*max(0,1-max(0,frame-begin-span)/{fps * 2.4})",
        "smoke_density",
    )
    drv = puff.driver_add("hide_render").driver
    var = drv.variables.new()
    var.name = "enabled"
    var.targets[0].id_type = "SCENE"
    var.targets[0].id = scene
    var.targets[0].data_path = '["openpyro_volumes"]'
    drive(
        drv,
        scene,
        strip,
        f"not enabled or frame<begin or frame>=begin+span+{fps * 2.4}",
    )
