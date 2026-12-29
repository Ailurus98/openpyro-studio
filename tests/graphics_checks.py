import sys
from pathlib import Path
import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from openpyro import model, service, design  # noqa: E402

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
# Smoke is deposited along each moving arm, survives the strip, and scrubs back.
demo = model.project("Fan trails", 24)
demo.update(quality="Cinema", minimum_end=130)
demo["cues"] = [model.cue("Gold Fan", 6, duration=48)]
service.new_scene(demo)
s = bpy.context.scene
trails = [o for o in s.objects if o.name.startswith("Cooling smoke trail")]
assert trails


def evaluated_trails():
    graph = bpy.context.evaluated_depsgraph_get()
    return [obj.evaluated_get(graph) for obj in trails]


s.frame_set(7)
assert any(o.hide_render for o in evaluated_trails())
s.frame_set(55)
assert all(not o.hide_render and o.color[3] > 0 for o in evaluated_trails())
positions = [o.location.copy() for o in evaluated_trails()]
s.frame_set(125)
assert all(o.hide_render for o in evaluated_trails())
s.frame_set(55)
assert positions == [o.location for o in evaluated_trails()]
service.execute("configure_quality", dict(quality="Preview"))
assert all(o.hide_viewport for o in trails)

# Photographic cues replace the preview mesh with closed, emitting gas.
photo = model.project("Cold seek", 30)
jet = model.cue("Flame Burst", 10, duration=36, seed=110)
fan = model.cue("Gold Fan", 10, track=2, duration=52, z=0)
photo.update(
    cues=[jet, fan], quality="Cinema", view_mode="Photographic", minimum_end=150
)
service.new_scene(photo)
s = bpy.context.scene


def actor(cue):
    return next(o for o in s.objects if o.get("openpyro_id") == cue["id"])


def sample_jet(frame):
    s.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    obj = actor(jet).evaluated_get(graph)
    children = [child.evaluated_get(graph) for child in actor(jet).children]
    tree = obj.active_material.node_tree
    output = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL")
    assert output.inputs["Volume"].is_linked and not output.inputs["Surface"].is_linked
    power = next(o.data.energy for o in children if o.get("openpyro_lamp"))
    fuel = next(n.outputs[0].default_value for n in tree.nodes if n.label == "Fuel")
    smoke = sum(
        o.color[3] for o in children if o.get("openpyro_smoke") and not o.hide_render
    )
    return power, fuel, smoke


assert sample_jet(1) == (0, 0, 0)
assert actor(fan)["openpyro_embers"] > 1000
burning = sample_jet(24)
assert burning[0] > 100 and burning[1] > 0
assert sample_jet(56)[:2] == (0, 0) and sample_jet(56)[2] > 0
assert sample_jet(24) == burning
service.execute(
    "configure_environment", dict(environment="Night", view_mode="Designer")
)
assert not actor(jet).get("openpyro_flame_volume")
assert not actor(fan).get("openpyro_embers")
service.execute(
    "configure_environment", dict(environment="Night", view_mode="Photographic")
)
assert sample_jet(24) == burning
# Optional post-roll extends the output range but leaves cue times unchanged.
gold = model.project("Tail", 30)
willow = model.cue("Willow", 1, duration=91, seed=127)
gold.update(cues=[willow], quality="Cinema", view_mode="Photographic")
service.new_scene(gold)
s = bpy.context.scene
assert s.frame_end == 91
settings = {"tail": 2, "direction": 90, "budget": 4000,
            "diffusion": 1.5, "dissipation": 0.75}
service.execute("configure_environment", dict(environment="Night", physics=settings))
assert service.read(s)["physics"] == settings
assert s.frame_end == 151 and service.read(s)["cues"][0]["duration"] == 91
assert 0 < actor(willow)["openpyro_embers"] <= settings["budget"]
s.frame_set(93)
graph = bpy.context.evaluated_depsgraph_get()
assert len(actor(willow).evaluated_get(graph).data.vertices) > 0
assert all(fc.driver.is_valid for obj in s.objects if obj.animation_data
           for fc in obj.animation_data.drivers)
s.frame_set(151)
assert len(actor(willow).evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices) == 0
print("GRAPHICS_CONTROLS_OK", bpy.app.version_string)
