"""Optional graphical smoke test in a disposable factory-startup Blender process."""

import sys
import traceback
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import openpyro
from openpyro import bridge, service

openpyro.register()
original = bpy.context.window.workspace.name


def verify():
    try:
        win = bpy.context.window_manager.windows[0]
        assert win.workspace.get("openpyro_workspace"), win.workspace.name
        assert any(a.type == "SEQUENCE_EDITOR" for a in win.screen.areas)
        assert original in bpy.data.workspaces
        assert len(service.read(win.scene)["cues"]) == 1
        assert bpy.app.timers.is_registered(bridge.tick)
        print("OPENPYRO_WINDOW_CHECKS_PASSED", flush=True)
    except Exception:
        traceback.print_exc()
    finally:
        openpyro.unregister()
        bpy.ops.wm.quit_blender()
    return None


def run():
    try:
        win = bpy.context.window_manager.windows[0]
        area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
        region = next(r for r in area.regions if r.type == "WINDOW")
        with bpy.context.temp_override(window=win, area=area, region=region):
            assert bpy.ops.openpyro.action(op="create_project") == {"FINISHED"}
            assert bpy.ops.openpyro.action(op="workspace") == {"FINISHED"}
            assert bpy.ops.openpyro.action(op="add_visual_effect") == {"FINISHED"}
            bridge.start()
        bpy.app.timers.register(verify, first_interval=2)
    except Exception:
        traceback.print_exc()
        bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(run, first_interval=1)
