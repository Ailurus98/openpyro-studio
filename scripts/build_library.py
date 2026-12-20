"""Build original thumbnails, presets and a native Asset Browser library with Blender."""

import json
import os
import sys
from pathlib import Path
import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from openpyro import service, model, particles

dest = Path(os.environ["OPENPYRO_LIBRARY_OUT"])
dest.mkdir(parents=True, exist_ok=True)
thumbs = root / "openpyro" / "thumbnails"
thumbs.mkdir(exist_ok=True)
service.execute("create_project", {"name": "OpenPyro • effect library"})
scene = bpy.context.scene
scene.render.resolution_x = scene.render.resolution_y = 256
scene.camera.data.lens = 82
scene.cycles.samples = 8
assets = set()
for index, kind in enumerate(model.KINDS):
    flame = kind in model.FLAMES
    p = service.execute(
        "add_visual_effect",
        dict(
            kind=kind,
            color="#ff4205" if flame else model.COLORS[index % 5],
            duration=14 if kind == "Flame Burst" else 64,
            end_color="#ff9b19" if flame else "#ffddaa",
            z=0 if flame else 6,
            seed=7,
        ),
    )
    c = p["cues"][-1]
    scene.camera.location.z = 2.7 if flame else 6.8
    scene.camera.data.lens = 145 if flame else 82
    scene.frame_set(5 if kind == "Flame Burst" else 38 if kind in particles.GHOSTS else 31)
    file = thumbs / (kind + ".png")
    scene.render.filepath = str(file)
    if not file.exists() or not os.environ.get("OPENPYRO_REUSE_ICONS"):
        bpy.ops.render.render(write_still=True, scene=scene.name)
    obj = next(o for o in scene.objects if o.get("openpyro_id") == c["id"])
    deps = bpy.context.evaluated_depsgraph_get()
    baked = bpy.data.meshes.new_from_object(obj.evaluated_get(deps), depsgraph=deps)
    sample = bpy.data.objects.new(kind + " • preview", baked)
    sample.scale = obj.scale
    sample.asset_mark()
    sample.asset_data.description = (
        kind + " visual cue. Use Place OpenPyro Cue in the Asset Browser context menu."
    )
    sample.asset_data.tags.new("OpenPyro/" + kind)
    with bpy.context.temp_override(id=sample):
        bpy.ops.ed.lib_id_load_custom_preview(filepath=str(file))
    assets.add(sample)
    doc = model.project(kind)
    doc["cues"] = [c]
    (dest / (kind + ".opreset")).write_text(json.dumps(doc, indent=2), encoding="utf8")
    service.execute("remove_visual_effect", dict(cue_id=c["id"], confirm=True))
bpy.data.libraries.write(
    str(dest / "OpenPyro Effects.blend"), assets, fake_user=True, compress=True
)
