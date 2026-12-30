"""Compare identical Sky Run cache builds, alternating the backend each pair."""

import argparse
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from examples import render_sky_run as film
from openpyro import native, transport


def measure(backend, secondary):
    show = film.sky_run.project()
    original = transport.solve
    elapsed = 0.0
    calls = 0

    def timed(*args, **kwargs):
        nonlocal elapsed, calls
        start = perf_counter()
        result = original(*args, **kwargs)
        elapsed += perf_counter() - start
        calls += 1
        return result

    with patch.multiple(
        native, solver=backend, grains=native.grains if secondary else None,
        burn=native.burn if secondary else None,
    ), patch.object(transport, "solve", timed):
        start = perf_counter()
        renderer = film.Renderer(show)
        total = perf_counter() - start
    assert calls and renderer.shells
    return calls, elapsed, total


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--primary-only", action="store_true",
                        help="Use the 8.0.1 Rust primary solver as the baseline")
    args = parser.parse_args()
    if not all((native.solver, native.grains, native.burn)):
        sys.exit("Run python scripts/build_transport.py first")
    runs = {"primary" if args.primary_only else "numpy": [], "rust": []}
    for i in range(5):
        for label in (list(runs) if i % 2 == 0 else reversed(runs)):
            row = measure(native.solver if label != "numpy" else None, label == "rust")
            print(label, row, flush=True)
            if i:  # Drop one warm-up per backend.
                runs[label].append(row)
    for label, rows in runs.items():
        print(label, "median calls, solver seconds, cache seconds:", *map(median, zip(*rows)))
