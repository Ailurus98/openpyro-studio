"""Reconcile native editor gestures after the timeline settles."""

import json
import bpy
from bpy.app.handlers import persistent
from . import bridge, compat, service, optics

last_seen = None
settled = None


@persistent
def before_load(*_):
    global last_seen, settled
    bridge.stop()
    service.history.clear()
    last_seen = settled = None


def tick():
    global last_seen, settled
    scene = bpy.context.scene
    if (
        scene
        and service.KEY in scene
        and scene.sequence_editor
        and not bpy.app.is_job_running("RENDER")
    ):
        if last_seen is None or scene.session_uid != last_seen[0]:
            restore_settings(scene)
        signature = (
            scene.session_uid,
            tuple(
                (
                    s.name,
                    s.get("openpyro_id"),
                    compat.start(s),
                    compat.end(s),
                    s.channel,
                )
                for s in scene.sequence_editor.strips
            ),
        )
        if signature == last_seen and signature != settled:
            try:
                service.read(scene)
            except (ValueError, TypeError, KeyError):
                # The user may still be positioning a strip on a valid channel.
                pass
            settled = signature
        last_seen = signature
    return 0.35


def restore_settings(scene):
    """Load this show's settings once, without overwriting edits during scrubs."""
    ui = getattr(bpy.context.window_manager, "openpyro_ui", None)
    if not ui or service.KEY not in scene:
        return
    p = json.loads(scene[service.KEY])
    for name in (
        *optics.DEFAULTS,
        "wind",
        "glow",
        "shutter",
        "exposure",
        "smoke",
        "smoke_density",
        "smoke_drift",
        "camera",
        "environment",
        "quality",
    ):
        if name in p or name in optics.DEFAULTS:
            setattr(ui, name, p.get(name, optics.DEFAULTS.get(name)))
