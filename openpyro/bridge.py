"""Single-user, local filesystem transport, serviced by Blender's application timer."""

import hmac
import json
import re
import secrets
import shutil
import tempfile
import time
from pathlib import Path
import bpy
from . import service

ALLOWED = frozenset(
    """create_project inspect_project list_visual_effects add_visual_effect
modify_visual_effect remove_visual_effect inspect_timeline edit_visual_sequence import_audio
analyze_music generate_virtual_choreography configure_camera configure_environment configure_quality
validate_project render_preview render_animation save_project load_project export_video
undo_operation redo_operation audio_analysis scene_metadata render_configuration documentation
export_collection place_collection list_collections export_storyboard export_cue_sheet""".split()
)
folder = None
secret = None
pending = None
approved = None


def start():
    global folder, secret
    if folder:
        return str(folder)
    folder = Path(tempfile.mkdtemp(prefix="openpyro-"))
    secret = secrets.token_hex(32)
    (folder / "capability").write_text(secret, encoding="ascii")
    bpy.app.timers.register(tick, first_interval=0.05)
    return str(folder)


def stop(*_):
    global folder, secret, pending, approved
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    if folder:
        shutil.rmtree(folder, ignore_errors=True)
    folder = secret = pending = approved = None


def approve():
    global pending, approved
    if not pending or pending[1] < time.time():
        raise ValueError("Approval request has expired")
    approved, pending = pending, None


def dispatch(req):
    global approved, pending
    if (
        not isinstance(req, dict)
        or not isinstance(req.get("token"), str)
        or not hmac.compare_digest(req["token"], secret)
    ):
        raise ValueError("Invalid session capability")
    if not time.time() <= req["deadline"] <= time.time() + 1810:
        raise ValueError("Request expired")
    op, a = req["op"], req["args"]
    if op not in ALLOWED or not isinstance(a, dict):
        raise ValueError("Unsupported command")
    replacing_audio = (
        op == "import_audio"
        and bpy.context.scene.get(service.KEY)
        and service.read(bpy.context.scene)["audio"] is not None
    )
    if (
        op in {"remove_visual_effect", "undo_operation", "redo_operation"}
        or replacing_audio
    ):
        key = (
            op,
            json.dumps(a, sort_keys=True),
            bpy.context.scene.session_uid,
            json.dumps(service.read(bpy.context.scene), sort_keys=True),
        )
        if not approved or approved[0] != key or approved[1] < time.time():
            pending = (key, time.time() + 120)
            for area in bpy.context.screen.areas if bpy.context.screen else ():
                area.tag_redraw()
            raise ValueError(
                "Approve this edit in the Blender sidebar, then repeat the same request"
            )
        approved = None
    return service.execute(op, a)


def tick():
    if folder is None:
        return None
    for path in folder.glob("*.request"):
        if not re.fullmatch("[0-9a-f]{32}\\.request", path.name):
            continue
        try:
            if path.is_symlink() or path.stat().st_size > 131072:
                raise ValueError("Request too large or invalid")
            result = {
                "ok": True,
                "value": dispatch(json.loads(path.read_text(encoding="utf8"))),
            }
        except Exception as e:
            result = {"ok": False, "error": str(e)}
        finally:
            path.unlink(missing_ok=True)
        if folder:
            out = path.with_suffix(".writing")
            out.write_text(json.dumps(result, allow_nan=False), encoding="utf8")
            out.replace(path.with_suffix(".reply"))
        break
    return 0.06
