"""Paired fixed-seed Sky Run benchmark. Run from the repository root."""

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import psutil

FRAMES = (11, 21, 25, 32, 64, 264, 391, 478, 533, 635, 662, 679)


def measure(root, output):
    sys.path.insert(0, str(root.resolve()))
    from examples import render_sky_run as film

    output.mkdir(parents=True, exist_ok=True)
    process = psutil.Process()
    show = film.sky_run.project()
    t0 = time.perf_counter()
    renderer = film.Renderer(show)
    build = time.perf_counter() - t0
    for n in (21, 533):
        renderer.frame(n)
    cpu = process.cpu_times()
    times = []
    for n in FRAMES:
        t0 = time.perf_counter()
        image = renderer.frame(n)
        times.append(time.perf_counter() - t0)
        if not cv2.imwrite(str(output / f"{n}.png"), image):
            raise OSError(f"Cannot save frame {n}")
    used = process.cpu_times()
    stats = {
        "cache_s": build,
        "frames": FRAMES,
        "frame_s": times,
        "render_s": sum(times),
        "cpu_s_including_png": used.user + used.system - cpu.user - cpu.system,
        "peak_working_set_bytes": getattr(process.memory_info(), "peak_wset", None),
        "primary": sum(len(b.xyz) for b in renderer.shells),
        "fragments": sum(len(b.grains[0]) for b in renderer.shells if b.grains),
        "jet_grains": sum(
            len(b.grains[0]) if isinstance(b.grains, tuple) else len(b.grains)
            for b in renderer.torches
        ),
        "smoke": len(renderer.events),
        "resolution": [film.W, film.H],
        "fps": show["fps"],
        "quality": show.get("physics", {}).get("quality", "default"),
    }
    (output / "stats.json").write_text(json.dumps(stats, indent=2), encoding="utf8")
    print(json.dumps(stats), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    args = parser.parse_args()
    measure(args.root, args.output)
