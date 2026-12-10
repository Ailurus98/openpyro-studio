"""Exercise old shows, native stage edits and soundtrack bounds on both LTS builds."""

from pathlib import Path
import os
import shutil
import sys
import tempfile

import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import openpyro
from openpyro import service, compat, festival

openpyro.register()
with tempfile.TemporaryDirectory() as tmp:
    os.environ["OPENPYRO_EXCHANGE"] = tmp
    for name in ("Afterglow", "Breakwater", "Neon"):
        archive = name + ".opyro"
        shutil.copyfile(root / "examples" / archive, Path(tmp) / archive)
        p = service.execute("load_project", {"filename": archive})
        assert service.read(bpy.context.scene)["cues"] == p["cues"]
        copy = Path(service.execute("save_project")["path"])
        again = service.execute("load_project", {"filename": copy.name})
        assert p["cues"] == again["cues"]
        sheet = Path(service.execute("export_cue_sheet")["path"]).read_text("utf8")
        assert sheet.count('class="cue"') == len(p["cues"])
        if name == "Breakwater":
            assert "Silent show" in sheet and 'class="music"' not in sheet
        print(name, "reopened", len(p["cues"]), flush=True)

    scene = bpy.context.scene
    sound = next(s for s in scene.sequence_editor.strips if s.get("openpyro_audio"))
    setattr(sound, compat.LEFT_TRIM, 12)
    setattr(sound, compat.RIGHT_TRIM, 12)
    setattr(sound, compat.CONTENT_START, getattr(sound, compat.CONTENT_START) + 6)
    sheet = Path(service.execute("export_cue_sheet")["path"]).read_text("utf8")
    assert "<td>00:00.750</td><td>19</td><td>Beat 2 · Onset 2</td>" in sheet
    assert "Beat 1 ·" not in sheet and "Beat 12 ·" not in sheet
    assert sheet.count('class="music"') == 10
    assert "00:00.000</td><td>1</td><td>Flame Burst" in sheet
    print("MARKERS_OK", flush=True)
    ui = bpy.context.window_manager.openpyro_ui
    custom = bpy.data.collections.new("User scenery")
    prop = bpy.data.objects.new("Edited prop", None)
    custom.objects.link(prop)
    prop.location.x = 8.5
    ui.stage_source = custom
    assert bpy.ops.openpyro.action(op="stage_set", uid="custom") == {"FINISHED"}
    assert any(obj.instance_collection == custom for obj in scene.objects)
    original = bpy.data.objects.new(
        "Concert lens", bpy.data.cameras.new("Artist camera")
    )
    scene.collection.objects.link(original)
    original.location.x = 11
    original.keyframe_insert(data_path="location", frame=1)
    ui.show_camera = original
    for view in (*festival.VIEWS, "Camera"):
        scene.frame_set(25)
        assert bpy.ops.openpyro.action(op="stage_view", uid=view) == {"FINISHED"}
        assert scene.frame_current == 25
        if view != "Camera":
            assert scene.camera["openpyro_stage_view"] == view
            if view == "Side stage":
                scene.camera.location.x = 23
    assert scene.camera == original
    service.execute("configure_quality", {"quality": "Cinema"})
    assert scene.camera == original and original.animation_data.action
    ui.kind = "Flame Burst"
    ui.width = 1.45
    ui.size = 3.2
    ui.duration = 10
    ui.track = 16
    ui.group = "Lights <&>"
    assert bpy.ops.openpyro.action(op="add_visual_effect") == {"FINISHED"}
    uid = service.read(scene)["cues"][-1]["id"]
    ui.width = 1.8
    assert bpy.ops.openpyro.action(op="modify_visual_effect", uid=uid) == {"FINISHED"}
    assert abs(service.read(scene)["cues"][-1]["width"] - 1.8) < 0.0001
    assert "Lights &lt;&amp;&gt;" in Path(
        service.execute("export_cue_sheet")["path"]
    ).read_text("utf8")
    print("UI_OK", flush=True)
    path = str(Path(tmp) / "Stage.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    bpy.ops.wm.open_mainfile(filepath=path)
    scene = bpy.context.scene
    assert scene.camera.name == "Concert lens" and scene.camera.animation_data.action
    assert scene["openpyro_stage_source"].objects["Edited prop"].location.x == 8.5
    festival.activate(scene, "Side stage")
    assert scene.camera.location.x == 23
    festival.activate(scene, "Camera")
    assert scene.camera.name == "Concert lens"
    festival.choose_set(scene, None)
    assert any(
        c.get(festival.TAG) and not c.hide_render for c in scene.collection.children
    )
    print("STAGE_REOPEN_PASS", bpy.app.version_string, flush=True)
openpyro.unregister()
