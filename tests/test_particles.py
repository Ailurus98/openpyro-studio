"""Validate particle motion and compatibility with saved OpenPyro shows."""

from unittest import TestCase

import numpy as np

from openpyro import model, particles
from openpyro.paths import strokes


class MotionTests(TestCase):
    def test_batch_brightness_matches_vertex_samples(self):
        times = np.arange(65) / 64
        for kind in particles.PRESETS:
            with self.subTest(kind=kind):
                expected = [particles.emission(kind, 7, t, 19)[0] for t in times]
                gains = particles.emission_gain(kind, 7 * 37.89 + 19 * 0.73, times)
                np.testing.assert_allclose(gains, expected, atol=1e-12)

    def test_motion_controls(self):
        kind = "Nishiki Kamuro"
        path = next(strokes(kind, 4))
        flat = next(strokes(kind, 4, gravity=0))
        drag = next(strokes(kind, 4, drag=2))
        self.assertGreater(flat[-1][2], path[-1][2])
        self.assertGreater(abs(drag[12][0]), abs(path[12][0]))
        self.assertEqual(particles.emission(kind, 0, 0.7, 4, 0.5)[1], 0)
        self.assertGreater(particles.emission(kind, 0, 0.7, 4)[1], 0)

    def test_presets(self):
        self.assertEqual(len(set(model.KINDS)), 51)
        for kind, (count, tail) in particles.PRESETS.items():
            with self.subTest(kind=kind):
                self.assertEqual(len(list(strokes(kind, 19))), count)
                self.assertTrue(0 < tail < 1)

    def test_legacy_cues_and_bounds(self):
        p = model.project()
        c = model.cue()
        p["cues"] = [c]
        for name in model.MOTION:
            del c[name]
        q = model.validate(p)
        for name in model.MOTION:
            self.assertEqual(q["cues"][0][name], 1)
            self.assertNotIn(name, c)
            c[name] = -1
            with self.assertRaises(ValueError):
                model.validate(p)
            del c[name]
