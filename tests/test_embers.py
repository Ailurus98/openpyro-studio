"""The hierarchy must survive seeking, changes in detail, and version migration."""

from copy import deepcopy
from unittest import TestCase

import numpy as np

from openpyro import embers, model, simulation


class EmberTests(TestCase):
    def test_mesh_buffers_keep_tracks_disconnected(self):
        paths, dust = embers.trails(model.cue("Peony", seed=42), 0.9, 0.6, 0.7)
        for fragments in (None, dust):
            verts, edges, attrs = embers.mesh_buffers(paths, fragments)
            expected = [np.asarray(p.points, dtype="f") for p in paths]
            if fragments is not None:
                expected.extend(fragments.points)
            np.testing.assert_array_equal(verts, np.vstack(expected))
            ends = np.cumsum([len(curve) for curve in expected]) - 1
            starts = np.delete(np.arange(len(verts)), ends)
            np.testing.assert_array_equal(edges[:, 0], starts)
            np.testing.assert_array_equal(edges[:, 1], starts + 1)
            for values in attrs.values():
                self.assertEqual(values.shape, (len(verts),))
                self.assertTrue(values.flags.c_contiguous)
                self.assertEqual(values.dtype, np.float32)
            if fragments is not None:
                offset = sum(len(p.points) for p in paths)
                np.testing.assert_array_equal(
                    attrs["release"][offset:], np.repeat(dust.release, embers.KNOTS)
                )
                np.testing.assert_array_equal(
                    attrs["spark_energy"][offset:], (dust.energy * 19.5).ravel()
                )

    def test_flow(self):
        positions = np.random.default_rng(1).normal(size=(60, 3))
        step = 1.0e-5
        deriv = np.zeros(len(positions))
        for i, delta in enumerate(np.eye(3) * step):
            deriv += (
                embers.curl(positions + delta, 0.63)[:, i]
                - embers.curl(positions - delta, 0.63)[:, i]
            ) / (2 * step)
        np.testing.assert_allclose(deriv, 0, atol=1.0e-6)
        self.assertGreater(
            np.std(embers.curl(positions, 0) - embers.curl(positions, 1)), 0.05
        )

    def test_all_profiles(self):
        self.assertEqual(embers.PROFILES.keys(), simulation.PROFILES.keys())
        for kind in embers.PROFILES:
            with self.subTest(kind=kind):
                c = model.cue(kind, seed=144)
                old = deepcopy(c)
                paths, particles = embers.trails(c, 0.9, 0.6, 0.7)
                self.assertEqual(c, old)
                self.assertTrue(all(x.points.shape == (65, 3) for x in paths))
                for arr in particles:
                    self.assertTrue(np.isfinite(arr).all())
                self.assertGreater(len(particles.release), 50)
                self.assertTrue((particles.duration > 0).all())
                self.assertTrue(
                    (particles.release + particles.duration <= 1.000001).all()
                )
                self.assertTrue((np.diff(particles.heat, axis=1) >= 0).all())
                self.assertTrue((particles.energy[:, -1] == 0).all())
                self.assertGreater(np.std(particles.radius), 0.05)
                # A grain starts exactly on an interpolated primary.
                parents = np.array([x.points for x in paths])
                for idx in (0, -1):
                    t = float(particles.release[idx]) * 64
                    k = int(t)
                    src = parents[:, k] + (t - k) * (parents[:, k + 1] - parents[:, k])
                    self.assertLess(
                        np.linalg.norm(src - particles.points[idx, 0], axis=1).min(),
                        1.0e-5,
                    )

    def test_subsampling(self):
        c = model.cue("Kamuro", seed=521)
        paths, sparse = embers.trails(c, 0.9, 0.55, 0.22)
        other, dense = embers.trails(c, 0.9, 0.55, 1.0)
        for p, q in zip(paths, other):
            np.testing.assert_array_equal(p.points, q.points)
        self.assertLess(len(sparse.radius), len(dense.radius))
        full = {row.tobytes() for row in dense.points}
        self.assertTrue(all(row.tobytes() in full for row in sparse.points))
        self.assertIsNone(embers.trails(c, 1.0, 1.0, 0.0)[1])

    def test_late_fragments_and_drag(self):
        # A stationary source isolates the fragments' motion from the shell.
        source = simulation.Stroke(
            np.zeros((65, 3)), np.ones(65), np.zeros(65), 1, 0.2, 1
        )
        c = model.cue("Kamuro", seed=521)
        dust = embers.generate(c, [source] * 50, 1, 0, 0, 2, variation=1)
        tiny = dust.radius < 0.28
        self.assertTrue(tiny.any())
        self.assertTrue((dust.release[tiny] > 0.65).all())
        # Compare similar flight times, before the end of the cue truncates
        # most of the longer-lived trajectories.
        span = (dust.duration > 0.18) & (dust.duration < 0.29)
        fall = -dust.points[:, -1, 2] / dust.duration
        self.assertGreater(
            np.median(fall[span & (dust.radius > 0.7)]),
            np.median(fall[span & (dust.radius < 0.4)]),
        )

    def test_extreme_controls(self):
        c = model.cue("Palm", seed=2**31 - 1, gravity=3, drag=0.1, ember_life=0.2)
        _, a = embers.trails(c, 1, 2, 1)
        _, b = embers.trails(c, 1, 2, 1)
        for x, y in zip(a, b):
            np.testing.assert_array_equal(x, y)
            self.assertTrue(np.isfinite(x).all())
