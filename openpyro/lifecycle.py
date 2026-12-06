"""Reconcile native editor gestures after the timeline settles."""

import bpy
from bpy.app.handlers import persistent
from . import bridge, compat, service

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
