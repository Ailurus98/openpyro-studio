"""Sample native Blender smoke animation and camera for the Quartet film pass."""

from pathlib import Path
from zipfile import ZipFile
import json
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from openpyro import service

out = root / "dist"
with ZipFile(out / "Quartet.opyro") as z:
    project = json.loads(z.read("project.json"))
service.new_scene(project)
scene = bpy.context.scene
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
graph = bpy.context.evaluated_depsgraph_get()
camera = scene.camera
projection = (
    camera.calc_matrix_camera(graph, x=1920, y=1080) @ camera.matrix_world.inverted()
)
puffs = [o for o in scene.objects if o.get("openpyro_smoke")]
samples = np.zeros((240, len(puffs), 14))
for frame in range(240):
    scene.frame_set(1 + frame // 2, subframe=(frame % 2) * 0.5)
    for i, obj in enumerate(puffs):
        ev = obj.evaluated_get(graph)
        if ev.hide_render or ev.color[3] <= 0:
            continue
        samples[frame, i, :12] = np.array(ev.matrix_world)[:3].flatten()
        samples[frame, i, 12:] = [ev.color[3], ev.color[0]]
np.savez_compressed(
    out / "Quartet-motion.npz", camera=np.array(projection), smoke=samples
)
