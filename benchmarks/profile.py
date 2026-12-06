"""Blender construction and seek measurements, independent of render time."""

import json
import platform
import statistics
import sys
import time
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from openpyro import model, service
from openpyro.paths import strokes

times = []
for seed in range(30):
    t = time.perf_counter()
    list(strokes("Chrysanthemum", seed))
    times.append((time.perf_counter() - t) * 1000)
p = model.project("Benchmark")
p["cues"] = [
    model.cue(
        model.KINDS[i % 11], start=1 + i * 4, track=1 + i % 16, duration=48, seed=i
    )
    for i in range(64)
]
t = time.perf_counter()
service.new_scene(p)
construction = time.perf_counter() - t
seek = []
for f in range(12, 240, 7):
    t = time.perf_counter()
    bpy.context.scene.frame_set(f)
    bpy.context.view_layer.update()
    seek.append((time.perf_counter() - t) * 1000)
print(
    "OPENPYRO_BENCH "
    + json.dumps(
        dict(
            blender=bpy.app.version_string,
            platform=platform.platform(),
            cues=64,
            path_median_ms=round(statistics.median(times), 2),
            build_seconds=round(construction, 3),
            seek_median_ms=round(statistics.median(seek), 2),
            seek_max_ms=round(max(seek), 2),
        )
    )
)
