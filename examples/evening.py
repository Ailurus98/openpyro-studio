"""Generate a portable example, native Blender scene and representative still."""

import os
import sys
from pathlib import Path
import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from openpyro import service

service.execute("create_project", {"name": "Afterglow", "fps": 24})
for kind, start, track, x, z, size, color, last, seed in [
    ("Willow", 1, 1, -5, 6.8, 3.5, "#ffbb58", "#ff8b36", 19),
    ("Peony", 9, 2, 4.5, 7.3, 3.2, "#ff75b1", "#cc71ff", 31),
    ("Ring", 15, 3, -0.2, 9.1, 2.6, "#82d6ff", "#a1faff", 37),
    ("Fountain", 6, 4, -1.6, 2.4, 2.2, "#ffaa54", "#fff0b0", 42),
    ("Fountain", 11, 5, 2.1, 2.1, 2.4, "#e79b66", "#ffdb99", 58),
    ("Chrysanthemum", 65, 1, 0, 7.5, 4.8, "#79b9ff", "#ffb97c", 81),
]:
    service.execute(
        "add_visual_effect",
        dict(
            kind=kind,
            start=start,
            track=track,
            x=x,
            z=z,
            size=size,
            color=color,
            end_color=last,
            seed=seed,
            duration=64,
            group="Afterglow",
        ),
    )
sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import write_score

audio = service.exchange() / "Afterglow.wav"
write_score(audio)
service.execute("import_audio", {"filename": audio.name})
service.execute("analyze_music")
s = bpy.context.scene
s.frame_set(36)
for screen in bpy.data.screens:
    for a in screen.areas:
        if a.type == "VIEW_3D":
            a.spaces.active.region_3d.view_perspective = "CAMERA"
            a.spaces.active.shading.color_type = "MATERIAL"
            a.spaces.active.overlay.show_overlays = False
service.save(service.read(s))
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(service.exchange() / "Afterglow.blend"))
print(service.execute("render_preview", {"frame": 36}))
if os.environ.get("OPENPYRO_DEMO_VIDEO") == "1":
    print(service.execute("export_video"))
