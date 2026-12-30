"""Run in a disposable foreground Blender with --factory-startup, never a live show."""

import sys
import traceback
from pathlib import Path

import bpy

if "--factory-startup" not in sys.argv or bpy.data.filepath or bpy.app.background:
    raise RuntimeError("Use a fresh foreground Blender with --factory-startup")

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import openpyro
from openpyro import service

out = root / "build" / ("themes-" + bpy.app.version_string.split()[0])
out.mkdir(parents=True, exist_ok=True)
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
openpyro.register()


def exercise():
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
    area.spaces.active.show_region_ui = True
    yield 0.7
    region = next(r for r in area.regions if r.type == "UI")
    region.active_panel_category = "OpenPyro"
    yield 0.6
    assert region.active_panel_category == "OpenPyro"
    ui = bpy.context.window_manager.openpyro_ui
    scene = window.scene
    themes = sorted(p for folder in bpy.utils.preset_paths("interface_theme")
                    for p in Path(folder).glob("*.xml"))
    assert themes
    for state in ("Welcome", "Empty", "CUES", "Search", "Flame", "SCENE", "OUTPUT", "SHOW"):
        with bpy.context.temp_override(window=window, area=area, region=region):
            if state == "Empty":
                action = bpy.ops.openpyro.action
                assert action(op="create_project") == {"FINISHED"}
                scene = window.scene
            elif state == "CUES":
                for i in range(7):
                    scene.frame_set(1 + 80 * i)
                    ui.group = "Opening" if i < 6 else "Finale"
                    assert action(op="add_visual_effect") == {"FINISHED"}
                assert action(op="cue_page", uid="1") == {"FINISHED"}
                uid = service.read(scene)["cues"][-1]["id"]
                assert action(op="select", uid=uid) == {"FINISHED"}
                assert ui.group == "Finale" and scene.frame_current == 481
                ui.size = 3.25
                assert action(op="modify_visual_effect") == {"FINISHED"}
                assert service.read(scene)["cues"][-1]["size"] == 3.25
                ui.search = "opening"
                assert ui.cue_page == 0
                ui.search = ""
                assert action(op="select", uid=service.read(scene)["cues"][0]["id"]) == {"FINISHED"}
            elif state == "Search":
                ui.search = "missing"
            elif state == "Flame":
                ui.search = "Finale"
                ui.kind = "Flame Burst"
            elif state != "Welcome":
                ui.section = state
                ui.view_mode = "Photographic"
                ui.smoke = False
        for theme in themes:
            assert bpy.ops.script.execute_preset(
                filepath=str(theme), menu_idname="USERPREF_MT_interface_theme_presets"
            ) == {"FINISHED"}
            area.tag_redraw()
            yield 0.7
            path = out / f"{theme.stem}-{state}.png"
            with bpy.context.temp_override(window=window, area=area, region=region):
                assert bpy.ops.screen.screenshot_area(filepath=str(path)) == {"FINISHED"}
            print("CAPTURE", path.name, region.width, region.height, flush=True)
            yield 0.1
    openpyro.unregister()
    area.tag_redraw()
    yield 0.8
    print("THEME_CHECKS_OK", flush=True)


steps = exercise()


def tick():
    try:
        return next(steps)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1.0)
