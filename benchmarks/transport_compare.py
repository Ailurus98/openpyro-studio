"""Compare identical Sky Run cache builds, alternating the backend each pair."""

from pathlib import Path
from statistics import median
import sys
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from examples import render_sky_run as film
from openpyro import native, transport


def measure(backend):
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

    with patch.object(native, "solver", backend), patch.object(transport, "solve", timed):
        start = perf_counter()
        renderer = film.Renderer(show)
        total = perf_counter() - start
    assert calls and renderer.shells
    return calls, elapsed, total


if __name__ == "__main__":
    if native.solver is None:
        sys.exit("Run python scripts/build_transport.py first")
    runs = {"numpy": [], "rust": []}
    for i in range(5):
        for label in (list(runs) if i % 2 == 0 else reversed(runs)):
            row = measure(native.solver if label == "rust" else None)
            print(label, row, flush=True)
            if i:  # Drop one warm-up per backend.
                runs[label].append(row)
    for label, rows in runs.items():
        print(label, "median calls, solver seconds, cache seconds:", *map(median, zip(*rows)))
