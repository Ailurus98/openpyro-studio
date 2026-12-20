"""Exercise the photographic pipeline in both Blender LTS builds."""

from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import openpyro
from openpyro import compat, lifecycle, model, service

openpyro.register()
p = model.project("Waterfront checks", 48)
cue = model.cue("Willow", 64, seed=83, track=39, duration=60, x=2)
p.update(
    camera="Waterfront",
    quality="Cinema",
    view_mode="Photographic",
    irregularity=0.9,
    iso=800,
    lens_mm=42,
    wind=0.16,
    minimum_end=250,
    cues=[cue],
)
service.new_scene(p)
s = bpy.context.scene
lifecycle.tick()
u = bpy.context.window_manager.openpyro_ui
assert u.view_mode == "Photographic" and u.iso == 800
assert s.render.resolution_x == 1920 and s.render.resolution_y == 1080
assert s.camera.data.lens == 42 and abs(s.view_settings.exposure - 0.55) < 1e-5
assert len([o for o in s.objects if o.get("openpyro_harbor")]) == 3
assert service.strips(s)[cue["id"]].channel == 40


def burst():
    return next(o for o in s.objects if o.get("openpyro_id") == cue["id"])


def sample(frame):
    s.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    root = burst()
    lift = next(o for o in root.children if o.get("openpyro_ascent"))
    cloud = next(o for o in root.children if o.name.startswith("Drifting burst smoke"))
    smoke = cloud.evaluated_get(graph)
    body = root.evaluated_get(graph).data
    if body.vertices:
        assert all(
            a in body.attributes
            for a in (
                "trajectory",
                "spark_heat",
                "spark_radius",
                "cooling",
                "spark_energy",
            )
        )
    return (
        len(body.vertices),
        len(lift.evaluated_get(graph).data.vertices),
        smoke.hide_render,
        smoke.color[3],
        tuple(smoke.location),
    )


def reflections():
    graph = bpy.context.evaluated_depsgraph_get()
    lamps = [
        o.evaluated_get(graph) for o in burst().children if o.get("openpyro_reflection")
    ]
    assert len(lamps) == 5
    return [(tuple(o.location), o.data.energy) for o in lamps]


assert sample(1)[:3] == (0, 0, True)
assert not any(power for _, power in reflections())
assert not burst().cycles.use_deform_motion
assert sample(63)[1] > 0
assert sample(64)[0] > 0 and sample(64)[1] == 0
# The flash can light existing haze. Fresh burst smoke builds over seconds
# independently of the show frame rate and survives the spark geometry.
assert sample(64)[2:4] == (True, 0.0)
lamp = next(o for o in burst().children if o.name.startswith("Cue illumination"))
pulse = lamp.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.energy
sample(67)
assert (
    lamp.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.energy < pulse * 0.1
)
assert sample(68)[2:4] == (True, 0.0)
assert 0 < sample(72)[3] < sample(78)[3] < sample(85)[3] < sample(92)[3]
active = sample(85)
specular = reflections()
assert all(power > 0 for _, power in specular)
assert burst()["openpyro_embers"] > 500
mesh = burst().evaluated_get(bpy.context.evaluated_depsgraph_get()).data


def attr(name):
    data = mesh.attributes[name].data
    arr = np.empty(len(data), dtype="f")
    data.foreach_get("value", arr)
    return arr


release = attr("release")
age = attr("spark_age")
end = release + attr("burn_span")
now = 21 / 59
assert (release > 0).any() and (release == 0).any()
assert np.all(release <= now + 1e-5) and np.all(end >= now - 1e-5)
assert np.all(age >= release - 1e-5) and np.all(age <= now + 1e-5)
assert np.min(np.abs(age[release > 0] - now)) < 1e-4
late = sample(148)
assert not any(power for _, power in reflections())
assert late[0] == 0 and not late[2] and late[3] > 0 and late[4][0] > active[4][0]
assert sample(250)[2]
assert sample(85) == active
strip = service.strips(s)[cue["id"]]
setattr(strip, compat.CONTENT_START, getattr(strip, compat.CONTENT_START) + 10)
assert service.read(s)["cues"][0]["start"] == 74
assert sample(64)[0] == 0 and sample(73)[1] > 0 and sample(74)[0] > 0
assert sample(78)[2:4] == (True, 0.0)
assert sample(95) == active
assert reflections() == specular
assert all(
    d.driver.is_valid
    for o in s.objects
    if o.animation_data
    for d in o.animation_data.drivers
)
u.ember_density = 0.11
prior_count = burst()["openpyro_embers"]
assert bpy.ops.openpyro.action(op="configure_environment") == {"FINISHED"}
assert 0 < burst()["openpyro_embers"] < prior_count
assert abs(service.read(s)["ember_density"] - 0.11) < 1e-5
u.view_mode = "Designer"
u.irregularity = 0.31
assert bpy.ops.openpyro.action(op="configure_environment") == {"FINISHED"}
updated = service.read(s)
assert updated["view_mode"] == "Designer" and abs(updated["irregularity"] - 0.31) < 1e-5
assert abs(s.camera.data.lens - 32.625) < 1e-5
assert abs(s.view_settings.exposure - p["exposure"]) < 1e-5
assert sample(95)[0] != active[0]
assert not burst()["openpyro_embers"]
service.execute("configure_camera", {"camera": "Audience"})
assert not any(o.get("openpyro_ascent") for o in s.objects)
assert len([o for o in s.objects if o.get("openpyro_smoke")]) == 1
service.execute("undo_operation")
assert sample(95)[1] == 0 and sample(73)[1] > 0


# The last spark is at begin + span - 1. Compare equal elapsed times
# through the residual smoke, including a backward seek.
def formation(fps):
    p = model.project("Smoke", fps)
    p.update(
        quality="Cinema",
        view_mode="Photographic",
        camera="Waterfront",
        cues=[
            model.cue(
                "Chrysanthemum", fps + 1, seed=642, size=4.4, duration=2 * fps + 1
            )
        ],
    )
    service.new_scene(p)
    s = bpy.context.scene
    cloud = next(o for o in s.objects if o.name.startswith("Drifting burst smoke"))
    samples = []
    for n in [0, 1, 2, 3, 4, 6, 9, 12, 18, 24, 36, 60, 9]:
        s.frame_set(fps + 1 + n * fps // 24)
        g = bpy.context.evaluated_depsgraph_get()
        co = cloud.evaluated_get(g)
        samples.append(co.color[3])
        assert all(
            d.driver.is_valid
            for o in s.objects
            if o.animation_data
            for d in o.animation_data.drivers
        )
        if n == 0:
            assert co.hide_render
            assert any(
                o.name.startswith("Cooling smoke trail")
                and o.evaluated_get(g).color[3] > 0
                for o in s.objects
            )
    assert samples[0] == samples[1] == samples[2] == 0
    assert (
        samples[3] < samples[5] < samples[7] < samples[8] and samples[-1] == samples[6]
    )
    return samples


np.testing.assert_allclose(formation(24), formation(48), atol=1e-5)

openpyro.unregister()
print("WATERFRONT_OK", bpy.app.version_string)
