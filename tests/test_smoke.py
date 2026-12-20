"""Check formation timing separately from light cast on older smoke."""

from importlib.util import find_spec
from unittest import TestCase, skipUnless

import numpy as np

from openpyro import model, simulation, smoke


class SmokeTests(TestCase):
    def test_formation(self):
        timings = [smoke.burst(17, i) for i in range(8)]
        self.assertEqual(timings, [smoke.burst(17, i) for i in range(8)])
        self.assertEqual(len(set(timings)), 8)
        for timing in timings:
            self.assertGreater(timing.delay, smoke.WAKE.delay)
            self.assertGreater(timing.rise, smoke.WAKE.rise)
            self.assertLess(timing.delay + timing.rise, 1)

    @skipUnless(find_spec("numba"), "Optional CPU film renderer")
    def test_isolated_burst(self):
        from examples import film_smoke as film

        def deposits(fps):
            c = model.cue("Willow", fps + 1, duration=2 * fps + 1, seed=17, size=4)
            up, lead = simulation.ascent((0, 0, 6), c["seed"])
            # End one parent early. It should never deposit a late wake.
            pts = np.zeros((65, 3))
            return np.array(list(film.deposits(c, [(pts, 0.25)], up, lead, fps)), "f")

        events = deposits(48)
        np.testing.assert_array_equal(events, deposits(24))
        self.assertTrue(np.any(events[:, 0] < 1))  # lift
        core = events[events[:, 9] > smoke.WAKE.delay]
        self.assertGreater(len(np.unique(core[:, 0])), 1)
        wake = events[np.isclose(events[:, 9], smoke.WAKE.delay)]
        self.assertEqual(len(wake), 1)
        self.assertLess(wake[0, 0], 1.5)

        def mass(age):
            grid = film.density(
                core, 1 + age, 0, 0, 0, 4, 1, film.NOISE, np.zeros_like(core[:, 1:4])
            )
            return grid.sum()

        self.assertEqual(mass(0.08), 0)
        early = mass(0.2)
        self.assertGreater(early, 0)
        self.assertLess(early, mass(0.65) * 0.1)
        self.assertGreater(mass(2.0), 0)
        self.assertEqual(mass(0.2), early)
        self.assertEqual(mass(4.3), 0)
