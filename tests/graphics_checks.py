import sys
from pathlib import Path
import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from openpyro import model, service, design

p = model.project("Graphics controls", 24)
p.update(camera="Harbor", quality="Cinema")
p["effects"]["Falling sparks"] = [
    design.layer("Ring", brightness=2.7, profile="Drooping")
]
p["cues"] = [
    model.cue("Falling sparks", 8, duration=12),
    model.cue("Spider", 21, duration=16),
]
service.new_scene(p)
s = bpy.context.scene
assert len([o for o in s.objects if o.get("openpyro_smoke")]) == 2
a = next(o for o in s.objects if o.get("openpyro_id") == p["cues"][0]["id"])
smoke = next(o for o in a.children if o.get("openpyro_smoke"))


def state(frame):
    s.frame_set(frame)
    evaluated = smoke.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return evaluated.hide_render, evaluated.location.copy(), evaluated.color[3]


assert state(7)[0]
visible, start, alpha = state(18)
assert not visible and alpha > 0
visible, drift, alpha = state(28)
assert not visible and drift.x > start.x and alpha > 0
assert state(85)[0]
assert state(28)[1] == drift
service.execute(
    "configure_environment",
    dict(
        environment="Night",
        shutter=0.16,
        glow=0.32,
        exposure=-0.7,
        smoke_drift=-0.8,
        smoke_density=0.25,
    ),
)
assert state(28)[1].x < 0 and s.render.use_motion_blur
assert abs(s.view_settings.exposure + 0.7) < 1e-5
service.execute("configure_quality", dict(quality="Preview"))
assert smoke.hide_viewport and not s["openpyro_volumes"]
legacy = design.layer()
del legacy["profile"], legacy["brightness"]
p["effects"]["Legacy"] = [legacy]
model.validate(p)
print("GRAPHICS_CONTROLS_OK", bpy.app.version_string)
