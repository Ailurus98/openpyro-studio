"""Run in factory-startup background Blender with --python-exit-code 1."""

import hashlib
import os
import sys
import tempfile
from pathlib import Path
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import openpyro
from openpyro import service, model, bridge, compat

openpyro.register()
# Blender interprets braces in some Windows sandbox temp paths as templates.
scratch = Path(__file__).resolve().parents[1] / "build"
scratch.mkdir(exist_ok=True)
tmp = tempfile.TemporaryDirectory(dir=scratch)
os.environ["OPENPYRO_EXCHANGE"] = tmp.name
assert bpy.ops.openpyro.action(op="create_project") == {"FINISHED"}
assert bpy.ops.openpyro.action(op="add_visual_effect") == {"FINISHED"}
scene = bpy.context.scene
p = service.read(scene)
uid = p["cues"][0]["id"]


def geometry(frame):
    scene.frame_set(frame)
    obj = next(o for o in scene.objects if o.get("openpyro_id") == uid)
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    points = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", points)
    return hashlib.sha256(points.tobytes()).hexdigest(), len(points)


for kind in model.KINDS:
    service.execute("modify_visual_effect", dict(cue_id=uid, changes={"kind": kind}))
    a = geometry(21)
    assert a[1] > 0 and geometry(36) != a and geometry(21) == a, kind
    assert geometry(70)[1] == 0, kind
# Sidebar settings round-trip through the same validated cue as the sequencer.
action = bpy.ops.openpyro.action
ui = bpy.context.window_manager.openpyro_ui
assert action(op="select", uid=uid) == {"FINISHED"}
ui.kind = "Nishiki Kamuro"
ui.gravity, ui.drag, ui.ember_life = 0.35, 2, 0.85
assert action(op="modify_visual_effect", uid=uid) == {"FINISHED"}
ui.gravity = 1
assert action(op="select", uid=uid) == {"FINISHED"}
assert (
    abs(ui.gravity - 0.35) < 1e-5 and ui.drag == 2 and abs(ui.ember_life - 0.85) < 1e-5
)
assert service.read(scene)["cues"][0]["kind"] == "Nishiki Kamuro"
service.execute(
    "modify_visual_effect",
    dict(cue_id=uid, changes={"kind": "Peony", **model.MOTION_DEFAULTS}),
)
s = service.strips(scene)[uid]
setattr(s, compat.CONTENT_START, getattr(s, compat.CONTENT_START) + 20)
assert service.read(scene)["cues"][0]["start"] == 21
assert geometry(18)[1] == 0 and geometry(40)[1] > 0
service.execute("configure_environment", dict(environment="Dusk"))
assert service.execute("undo_operation")["environment"] == "Night"
assert service.execute("redo_operation")["environment"] == "Dusk"
preset = Path(
    service.execute("export_collection", dict(name="Pair", cue_ids=[uid]))["path"]
)
service.execute("place_collection", dict(filename=preset.name, start=110, track=3))
assert len(service.read(scene)["cues"]) == 2
service.execute("undo_operation")
service.execute("configure_environment", dict(environment="Night"))
service.execute("configure_camera", dict(camera="Harbor"))
stage = [obj for obj in scene.objects if obj.get("openpyro_harbor")]
assert len(stage) == 3 and all(not obj.hide_render for obj in stage)
scene.frame_set(1)
assert abs(scene.camera.data.lens - 33.5625) < 0.01
scene.frame_set(1 + 9 * scene.render.fps)
assert abs(scene.camera.data.lens - 20.8125) < 0.01
service.execute("configure_camera", {"camera": "Stage View"})
(festival_set,) = [c for c in scene.collection.children if c.get("openpyro_festival")]
assert not festival_set.hide_render and scene.camera.data.lens == 31
assert all(obj.hide_render for obj in stage)
scene.frame_set(40)
service.execute("configure_camera", dict(camera="Orbit"))
assert all(obj.hide_render for obj in stage)
assert festival_set.hide_render
service.execute("configure_camera", {"camera": "Stage View"})
assert not festival_set.hide_render
assert [c for c in scene.collection.children if c.get("openpyro_festival")] == [
    festival_set
]
service.execute("configure_camera", {"camera": "Orbit"})
assert scene.camera.data.lens == 38
scene.render.resolution_x, scene.render.resolution_y = 192, 108


def pixels(frame):
    path = service.execute("render_preview", {"frame": frame})["path"]
    img = bpy.data.images.load(path, check_existing=False)
    data = np.empty(len(img.pixels), dtype=np.float32)
    img.pixels.foreach_get(data)
    bpy.data.images.remove(img)
    return data.reshape(-1, 4)[:, :3]


dark = pixels(1)
bright = pixels(42)
assert (
    np.max(dark) < 0.35 and np.max(bright) > 0.7 and np.count_nonzero(bright > 0.4) > 15
)
assert np.mean(abs(bright - pixels(42))) < 0.001
assert scene.frame_current == 40
story = Path(service.execute("export_storyboard")["path"])
assert story.exists() and len(list(story.parent.glob("*.png"))) == 1
# Verify that the video contains decoded, non-silent samples at the chosen offset.
import aud
import struct
import wave

tone = service.exchange() / "Test.wav"
with wave.open(str(tone), "wb") as sound:
    sound.setparams((1, 2, 8000, 0, "NONE", ""))
    sound.writeframes(
        b"".join(struct.pack("<h", int(9000 * np.sin(i * 0.12))) for i in range(6000))
    )
service.execute("import_audio", dict(filename=tone.name, start=5))
scene.frame_end = 16
movie = Path(service.execute("export_video")["path"])
decoded = aud.Sound.file(str(movie)).data().reshape(-1)
assert movie.stat().st_size > 1000 and np.max(np.abs(decoded)) > 0.08
assert np.mean(np.abs(decoded[:3000])) < 0.005
# Positive and negative authorization through the actual dispatcher.
bridge.start()
import time

req = dict(
    op="remove_visual_effect",
    args=dict(cue_id=uid, confirm=True),
    token=bridge.secret,
    deadline=time.time() + 30,
)
try:
    bridge.dispatch(req)
    raise AssertionError("Removal should require an in-editor approval")
except ValueError as exc:
    assert "Approve" in str(exc)
bridge.approve()
assert not bridge.dispatch(req)["cues"]
openpyro.unregister()
tmp.cleanup()
print("OPENPYRO_BLENDER_CHECKS_PASSED", bpy.app.version_string)
