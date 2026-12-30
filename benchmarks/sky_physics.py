"""Paired fixed-seed Sky Run benchmark. Run from the repository root."""

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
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
        "frames": list(FRAMES),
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
    return stats


def compare(reference, output, stats):
    baseline = json.loads((reference / "stats.json").read_text(encoding="utf8"))
    keys = ("frames", "resolution", "fps", "quality", "primary", "fragments", "jet_grains", "smoke")
    changed = [key for key in keys if baseline[key] != stats[key]]
    if changed:
        raise ValueError(f"Benchmark settings or counts differ: {', '.join(changed)}")
    for n in stats["frames"]:
        before, after = (
            cv2.imread(str(folder / f"{n}.png"), cv2.IMREAD_UNCHANGED)
            for folder in (reference, output)
        )
        if before is None or after is None:
            raise OSError(f"Cannot read frame {n} in both runs")
        if before.dtype != after.dtype or not np.array_equal(before, after):
            raise ValueError(f"Pixel mismatch in frame {n}")
    print(f"All {len(stats['frames'])} sampled frames match exactly.")
    for key in ("cache_s", "render_s", "cpu_s_including_png", "peak_working_set_bytes"):
        if baseline[key] and stats[key] is not None:
            print(f"{key}: {stats[key] / baseline[key] - 1:+.1%}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--compare", type=Path, help="Require exact agreement with a saved run")
    args = parser.parse_args()
    if args.compare and args.compare.resolve() == args.output.resolve():
        parser.error("Choose an output directory separate from the reference")
    result = measure(args.root, args.output)
    if args.compare:
        compare(args.compare, args.output, result)
