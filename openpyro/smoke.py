"""Smoke forms after deposition. Times are in seconds, independent of cue length."""

from typing import NamedTuple

from .simulation import stream


class Formation(NamedTuple):
    delay: float
    rise: float

    def driver(self, age):
        # The film kernel evaluates the same half-cosine in compiled code.
        return f"(.5-.5*cos(3.14159265*min(1,max(0,({age}-{self.delay:.5f})/{self.rise:.5f}))))"


LIFT = Formation(0.0, 0.24)
WAKE = Formation(0.045, 0.35)


def burst(seed, index=0):
    # Give overlapping cues, and individual pockets within a cue, distinct
    # cooling times. The center is still moving while optically thin.
    rng = stream(seed, 88123 + index)
    return Formation(rng.uniform(0.085, 0.15), rng.uniform(0.48, 0.68))
