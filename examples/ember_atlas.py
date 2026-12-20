import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from openpyro import model, particles, service

palette = [
    ("#ffc357", "#ff580e"),
    ("#23ffdf", "#049fff"),
    ("#ff267d", "#bc35ff"),
    ("#fff6cf", "#ffab44"),
    ("#9282ff", "#0aceff"),
]
p = model.project("Ember Atlas", 48)
p.update(quality="Cinema", glow=0.27, smoke_density=0.44, smoke_drift=0.24, wind=0.025)
for i, name in enumerate(particles.PRESETS):
    shot, slot = divmod(i, 3)
    a, b = palette[(i + shot) % 5]
    p["cues"].append(
        model.cue(
            name,
            1 + shot * 96 + abs(slot - 1) * 4,
            track=slot + 1,
            x=(slot - 1) * 7.65,
            y=0,
            z=6.65 if name in particles.CASCADES else 6,
            size=3.22,
            duration=92,
            seed=101 + i * 7,
            color=a,
            end_color=b,
            group="Act " + str(shot + 1),
        )
    )
for i, name in enumerate(
    [
        "Nishiki Kamuro",
        "Brocade Rain",
        "Nishiki Kamuro",
        "Multi Break",
        "Split Stars",
        "Multi Break",
        "Saturn",
        "Pixel Heart",
        "Saturn",
    ]
):
    row, slot = divmod(i, 3)
    a, b = palette[[0, 1, 0, 2, 3, 2, 1, 2, 1][i]]
    p["cues"].append(
        model.cue(
            name,
            961 + row * 20 + abs(slot - 1) * 4,
            track=i + 1,
            x=(slot - 1) * 7.2,
            y=3 - row * 2,
            z=[8.2, 6.3, 4.4][row],
            size=[4.25, 3.5, 2.7][row],
            duration=140 - row * 18,
            seed=741 + i,
            color=a,
            end_color=b,
            group="Finale",
        )
    )
with ZipFile(root / "examples" / "Ember Atlas.opyro", "w", ZIP_DEFLATED) as f:
    f.writestr("project.json", json.dumps(model.validate(p), indent=2))
service.new_scene(p)
s = bpy.context.scene
s.render.use_persistent_data = True
s.render.resolution_x = s.render.resolution_y = 256
s.cycles.samples = 6
s.cycles.use_denoising = False
s["openpyro_volumes"] = False
s.camera.data.lens = 110
for i, c in enumerate(p["cues"][:30]):
    s.camera.location.x = c["x"]
    s.frame_set(c["start"] + (56 if c["kind"] in particles.GHOSTS else 46))
    s.render.filepath = str(root / "openpyro" / "thumbnails" / (c["kind"] + ".png"))
    bpy.ops.render.render(write_still=True)
# Capture the evaluated centerlines of the four-sided trail meshes, including
# Blender's interpolated attributes. This keeps the film pass on the strip clock.
import numpy as np

s.camera.location.x = 0
s.camera.data.lens = 38
s["openpyro_volumes"] = True
s.render.resolution_x, s.render.resolution_y = 1920, 1080
cache = root / "dist" / "atlas"
cache.mkdir(parents=True, exist_ok=True)
graph = bpy.context.evaluated_depsgraph_get()
cam = (
    s.camera.calc_matrix_camera(graph, x=1920, y=1080)
    @ s.camera.matrix_world.inverted()
)
np.save(cache / "camera.npy", np.array(cam))
actors = {o["openpyro_id"]: o for o in s.objects if o.get("openpyro_id")}
puffs = [o for o in s.objects if o.get("openpyro_smoke")]
for frame in range(1, 1109):
    s.frame_set(frame)
    parts = []
    for i, c in enumerate(p["cues"]):
        if not c["start"] <= frame < c["start"] + c["duration"]:
            continue
        actor = actors[c["id"]].evaluated_get(graph)
        m = actor.data
        n = len(m.vertices)
        if not n:
            continue
        xyz = np.empty(n * 3, "f")
        m.vertices.foreach_get("co", xyz)
        pos = xyz.reshape(-1, 4, 3).mean(1)
        mat = np.array(actor.matrix_world)
        attrs = []
        for key in ("spark_age", "spark_energy", "trail_fraction"):
            a = np.empty(n, "f")
            m.attributes[key].data.foreach_get("value", a)
            attrs.append(a[::4])
        parts.append(
            np.column_stack(
                [pos @ mat[:3, :3].T + mat[:3, 3], *attrs, np.full(n // 4, i)]
            )
        )
    fog = []
    for o in puffs:
        e = o.evaluated_get(graph)
        if not e.hide_render and e.color[3] > 0.001:
            fog.append(
                [*np.array(e.matrix_world)[:3].flatten(), e.color[3], e.color[0]]
            )
    np.savez(
        cache / f"{frame}.npz",
        points=np.vstack(parts).astype("f") if parts else np.empty((0, 7), "f"),
        fog=np.array(fog, "f").reshape(-1, 14),
    )
    if frame % 100 == 0:
        print("Sampled", frame, flush=True)
