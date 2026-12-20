"""Flight across the harbor and through the final curtain of sparks."""

import math
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
FPS = 48
END = 250
FLIGHT_SETTINGS = dict(
    shutter=0.42,
    exposure=-0.62,
    smoke_density=0.83,
    highlight_color=0.37,
    grain=0.25,
    glow=0.185,
)


def pose(t):
    u = t / 5.5
    x = -5.5 + 7.0 * math.sin(3.09 * u)
    y = -25 + 6.05 * t
    z = 1.3 + 6.7 * (0.5 - 0.5 * math.cos(math.pi * min(1, u * 1.15)))
    pitch = math.radians(11 + 4 * math.sin(math.pi * u) - 44 * u**4)
    yaw = math.radians(5 * math.cos(math.pi * u))
    return (
        (x, y, z),
        (
            math.sin(yaw) * math.cos(pitch),
            math.cos(yaw) * math.cos(pitch),
            math.sin(pitch),
        ),
        1120 - 200 * math.sin(math.pi * u),
    )


def camera(t, p):
    import numpy as np

    eye, forward, focal = pose(t)
    right = np.cross(forward, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    return np.array(eye), np.stack([right, np.cross(forward, right), forward]), focal


def blender():
    import bpy
    from mathutils import Vector

    from openpyro import service
    from examples.render_harbor_lights import project

    show = project()
    show.update(minimum_end=END, **FLIGHT_SETTINGS)
    service.new_scene(show)
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    cam = scene.camera.copy()
    cam.data = cam.data.copy()
    cam.animation_data_clear()
    cam.data.animation_data_clear()
    cam.name = "Harbor flight"
    if "openpyro_camera" in cam:
        del cam["openpyro_camera"]
    scene.collection.objects.link(cam)
    scene.camera = cam
    assert scene.frame_end == END
    for frame in range(1, END + 1):
        eye, forward, focal = pose((frame - 1) / FPS)
        cam.location = eye
        cam.rotation_euler = Vector(forward).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = focal * cam.data.sensor_width / 1920
        cam.keyframe_insert(data_path="location", frame=frame)
        cam.keyframe_insert(data_path="rotation_euler", frame=frame)
        cam.data.keyframe_insert(data_path="lens", frame=frame)
    scene.frame_set(146)
    bpy.context.view_layer.update()
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.region_3d.view_perspective = "CAMERA"
            view.overlay.show_overlays = False
            view.shading.color_type = "MATERIAL"
            view.shading.light = "FLAT"
    dest = root / "dist/Harbor-Flight-Embers.blend"
    if dest.exists():
        raise FileExistsError(dest)
    bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=True)


if __name__ == "__main__":
    (root / "dist").mkdir(exist_ok=True)
    if "bpy" in sys.modules:
        blender()
    else:
        from examples import film, render_harbor_lights

        p = render_harbor_lights.project()
        p.update(**FLIGHT_SETTINGS)
        if "--check" in sys.argv:
            import cv2 as cv

            demo = film.Renderer(p, camera)
            for n in (20, 75, 123, 163, 192, 213, 231, 250):
                cv.imwrite(
                    str(root / f"dist/embers{n}.jpg"),
                    cv.resize(demo.frame(n), (640, 360), interpolation=cv.INTER_AREA),
                )
                print(n, flush=True)
        else:
            film.render(
                p, root / "dist/Harbor-Flight-Embers.mp4", camera=camera, end_frame=END
            )
