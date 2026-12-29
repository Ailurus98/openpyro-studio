"""Reproducible stereo sound effects from cue positions and the flight path."""

import wave

import numpy as np

from examples.sky_run import camera
from openpyro import model, simulation
from openpyro.paths import FANS

RATE = 48000


def soundtrack(show, frames, path):
    fps = show["fps"]
    output = np.zeros((round(frames * RATE / fps), 2))
    for cue in show["cues"]:
        seed = cue["seed"]
        rng = np.random.default_rng([seed, 0xFEED])
        start = (cue["start"] - 1) / fps
        duration = cue["duration"] / fps
        center = np.array([cue[k] for k in "xyz"])
        kind = cue["kind"]
        canopy = kind in (
            "Willow",
            "Kamuro",
            "Nishiki Kamuro",
            "Brocade Rain",
            "Brocade Crown",
        )

        def noise(n, width, rng=rng):
            # Unit-variance filtered turbulence. Independent bands for pressure,
            # report, rolling tail and the high-frequency burn.
            s = np.cumsum(rng.standard_normal(n + width))
            return (s[width:] - s[:-width]) / np.sqrt(width)

        def place(offset, signal, spread=0.0, start=start, center=center):
            at = start + offset
            eye, axes, _ = camera(max(0.0, at), show)
            direction = center - eye
            distance = max(1, np.linalg.norm(direction))
            pan = np.clip(1.45 * (axes[0] @ direction) / distance + spread, -0.95, 0.95)
            arrival = at + distance / 343
            left = max(0, round(-arrival * RATE))
            pos = max(0, round(arrival * RATE))
            length = min(len(signal) - left, len(output) - pos)
            if length > 0:
                levels = np.sqrt([1 - pan, 1 + pan]) * (8 / (6 + distance))
                output[pos : pos + length] += (
                    signal[left : left + length, None] * levels
                )

        if kind in model.FLAMES + FANS + ("Comet", "Fountain"):
            t = np.arange(round(RATE * duration)) / RATE
            u = t / duration
            if kind in model.FLAMES:
                body = (
                    0.28 * noise(len(t), 230)
                    + 0.17 * noise(len(t), 42)
                    + 0.046 * noise(len(t), 7)
                )
                place(
                    0,
                    body
                    * (0.88 + 1.48 * np.exp(-t * 23))
                    * np.minimum(1, (1 - u) * 2.3) ** 2,
                )
            else:
                place(
                    0,
                    (0.075 * noise(len(t), 8) + 0.035 * noise(len(t), 2))
                    * np.exp(-4 * u),
                )
            continue
        _, lead = simulation.ascent(center, seed)
        t = np.arange(round(lead * RATE)) / RATE
        launch = 0.27 * noise(len(t), 160) * np.exp(-t * 28)
        whoosh = (0.043 * noise(len(t), 14) + 0.016 * noise(len(t), 3)) * (1 - t / lead)
        place(-lead, launch + whoosh)
        t = np.arange(round(1.92 * RATE)) / RATE
        amount = (cue["size"] / 4) ** 1.33 * rng.uniform(0.8, 1.15)
        if kind == "Chrysanthemum":
            amount *= 1.34
        # A short pressure impulse, noisy break and much longer valley decay.
        x = t * rng.uniform(200, 330)
        pressure = (1 - x) * np.exp(-x) * 3.8
        report = (0.85 * noise(len(t), 4) + 0.69 * noise(len(t), 28)) * np.exp(-56 * t)
        body = noise(len(t), 191) * np.exp(-12 * t) + 0.43 * noise(
            len(t), 416
        ) * np.exp(-3.6 * t)
        place(0, (pressure + report + body) * amount)
        for direction in (-1, 1):
            place(
                rng.uniform(0.085, 0.21),
                amount * 0.19 * (body + 0.31 * report),
                direction * 0.73,
            )
        count = 370 if canopy else 210 if "Crack" in kind else 47
        for _ in range(count):
            delay = duration * (
                rng.uniform(0.11, 0.92) if canopy else 0.045 + 0.56 * rng.random() ** 2
            )
            n = int(rng.uniform(0.004, 0.042) * RATE)
            spark = noise(n, rng.integers(1, 8)) * np.exp(-np.arange(n) * 7 / n)
            place(delay, spark * rng.uniform(0.035, 0.21), rng.uniform(-0.92, 0.92))

    # Cross-channel reflections with a different delay at each ear.
    for delay, gain in ((0.23, 0.11), (0.49, 0.072), (0.76, 0.042)):
        n = round(RATE * delay)
        output[n:] += gain * output[:-n, ::-1]
    output *= np.clip(np.arange(len(output) - 1, -1, -1) / (RATE * 0.49), 0, 1)[:, None]
    samples = np.round(29200 * np.tanh(output * 0.84)).astype("<i2")
    with wave.open(str(path), "wb") as stream:
        stream.setparams((2, 2, RATE, len(samples), "NONE", ""))
        stream.writeframes(samples.tobytes())
