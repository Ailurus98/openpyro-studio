"""Validate particle motion and compatibility with saved OpenPyro shows."""

from unittest import TestCase
from math import sin

import numpy as np

from openpyro import model, particles
from openpyro.paths import strokes


class MotionTests(TestCase):
    def test_sparse_guides_match_full_paths(self):
        for kind in set(model.KINDS) - set(model.FLAMES):
            with self.subTest(kind=kind):
                paths = list(strokes(kind, 194, 0.77, 1.14))
                for j in (2, 4, -1):
                    sparse = strokes(kind, 194, 0.77, 1.14, sample_index=j)
                    self.assertEqual(list(sparse), [[path[j]] for path in paths])

    def test_preset_vertex_attributes(self):
        for kind, (count, _) in particles.PRESETS.items():
            with self.subTest(kind=kind):
                ages, energy = particles.preset_attributes(kind, count, 49, 18, 0.94)
                self.assertEqual(energy.shape, (count * 49,))
                self.assertEqual(energy.dtype, np.float32)
                for i in (0, 3, count - 1):
                    expected = []
                    for j in range(49):
                        t = j / 48
                        gain, fade = particles.emission(kind, i, t, 18, 0.94)
                        light = (2.6 + 4 * (0.5 + 0.5 * sin(i * 117.1))) * (1 - 0.82 * t**3)
                        expected.append(light * gain * fade * fade * (3 - 2 * fade))
                    np.testing.assert_array_equal(ages.reshape(-1, 49)[i], (np.arange(49) / 48).astype("f"))
                    np.testing.assert_allclose(energy.reshape(-1, 49)[i], expected, rtol=1e-6, atol=1e-8)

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
