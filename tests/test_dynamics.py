"""Regression checks for the shared cache, independent of Blender and the film."""

import unittest

import numpy as np

from openpyro import combustion, embers, model, physics, transport


class Dynamics(unittest.TestCase):
    def cue(self, kind="Willow", fps=30):
        return model.cue(kind, start=fps + 1, duration=2 * fps + 1, seed=127)

    def paths(self, kind="Willow", fps=30):
        return embers.trails(self.cue(kind, fps), 0.8, 0.6, 0.75, 0.34, fps)

    def test_rate_independent(self):
        for kind in ("Chrysanthemum", "Butterfly", "Willow", "Fountain"):
            paths, dust = self.paths(kind)
            for fps in (24, 60, 120):
                again, grains = self.paths(kind, fps)
                np.testing.assert_allclose(
                    [p.points for p in paths], [p.points for p in again], atol=1e-8
                )
                np.testing.assert_array_equal(dust.points, grains.points)
            self.assertTrue(
                all(np.min(p.energy) >= 0 and 0 < p.life <= 1 for p in paths)
            )
            self.assertTrue(np.isfinite(dust.points).all())

    def test_reservoir(self):
        with physics.configure(budget=50, per_effect=35, per_parent=2):
            self.assertEqual(len(self.paths()[1].release), 35)
            self.assertEqual(len(self.paths()[1].release), 15)
            self.assertIsNone(self.paths()[1])
        self.assertGreater(len(self.paths()[1].release), 50)
        with self.assertRaises(ValueError), physics.configure(steps=100):
            pass

    def test_inheritance(self):
        args = ([[0, 0, 0]], [0], [0], [1], (0, 0, 0), 4, 2, 0, 0)
        source = np.array([[0.02, -0.01, 0.03]])
        track = transport.solve(*args, source=source, onset=np.array([0.013]))[0]
        np.testing.assert_allclose(track[0], source[0])
        self.assertAlmostEqual(track[-1, 2] - track[0, 2], 0.08)
        self.assertGreater(track[1, 2], track[0, 2])

    def test_tail(self):
        with physics.configure(tail=2):
            dust = self.paths()[1]
            self.assertGreater(max(dust.release + dust.duration), 1)
            self.assertLessEqual(max(dust.release + dust.duration), 2)
        dust = self.paths()[1]
        self.assertLessEqual(max(dust.release + dust.duration), 1.000001)

    def test_heat_and_wind(self):
        for h in np.linspace(0, 1.4, 24):
            v = combustion.parcel(h, 0.35, 0.2, 0.1, 0.2, 0.1, 0.1, 1.0, 1.0, 1.0)
            self.assertTrue(min(v) >= 0 and np.isfinite(v).all())
        pos = np.array([[0.0, 0.0, 5.0], [0.0001, 0.0, 5.0]])
        with physics.configure(direction=90):
            v = transport.wind_field(pos, 1.0, 1.0, 0.1)
            self.assertGreater(v[0, 1], 0.7)
            self.assertLess(np.linalg.norm(v[0] - v[1]), 0.001)

    def test_quality(self):
        with physics.configure("preview"):
            coarse, d = self.paths()
        with physics.configure("cinematic"):
            fine, f = self.paths()
        self.assertLess(len(d.release), len(f.release))
        error = np.abs(
            np.array([p.points for p in coarse]) - np.array([p.points for p in fine])
        )
        self.assertLess(np.median(error), 0.02)

    def test_saved_settings(self):
        show = model.project()
        del show["physics"]
        self.assertEqual(model.validate(show)["physics"], {})
        show["physics"] = {
            "quality": "cinematic",
            "families": {"Willow": {"spark_life": 1.4}},
        }
        self.assertEqual(model.validate(show), show)
        for bad in (
            {"steps": 65},
            {"mass_spread": float("nan")},
            {"families": {"Ghost": {}}},
            {"quality": "fast"},
            {"fragmentation": True},
        ):
            show["physics"] = bad
            with self.assertRaises(ValueError):
                model.validate(show)

    def test_catalog(self):
        for kind in model.KINDS:
            if kind in model.FLAMES:
                continue
            with self.subTest(kind=kind):
                paths, dust = self.paths(kind)
                self.assertGreater(len(paths), 0)
                self.assertTrue(np.isfinite([p.points for p in paths]).all())
                if dust is not None:
                    self.assertTrue(np.all(dust.duration > 0))
                    self.assertTrue(np.isfinite(dust.energy).all())
                    self.assertGreaterEqual(dust.energy.min(), 0)

    def test_split_event(self):
        # No drag or gravity. The opposing kicks at a non-grid time leave
        # the centre of mass on the original path.
        start = 0.371
        for steps in (64, 128, 256):
            paths = transport.solve(
                [[1, 0, 1], [1, 0, 1]],
                [0, 0],
                [0, 0],
                [1, 1],
                (0, 0, 0),
                4,
                2,
                0,
                0,
                steps=steps,
                split=[start, start],
                impulse=[[0, 2, 0], [0, -2, 0]],
            )
            t = np.linspace(0, 1, 65)
            np.testing.assert_allclose(
                paths.mean(0), np.column_stack((t, t * 0, t)), atol=1e-12
            )
            np.testing.assert_allclose(
                paths[0, :, 1], 2 * np.maximum(0, t - start), atol=1e-12
            )

    def test_siblings(self):
        for kind, sibling in (
            ("Crossette", 1),
            ("Multi Break", 8),
            ("Crackle Cloud", 15),
        ):
            paths, _ = self.paths(kind)
            x, y = paths[0].points, paths[sibling].points
            np.testing.assert_array_equal(x[:15], y[:15])
            self.assertGreater(np.linalg.norm(x[45] - y[45]), 0.01)
            with physics.configure(families={kind: {"separation": 0.5}}):
                slower, _ = self.paths(kind)
            np.testing.assert_array_equal(x[:15], slower[0].points[:15])
            self.assertFalse(np.allclose(x[45], slower[0].points[45]))

    def test_jet_transport_and_soot(self):
        c = self.cue("Flame Column")
        with physics.configure(budget=20):
            a = combustion.jet_cache(c, 30, 0, 0, 64)[0]
            self.assertEqual(a.shape, (20, 65, 3))
            self.assertEqual(combustion.jet_cache(c, 30, 0, 0, 64)[0].size, 0)
        with physics.configure(direction=90, transition=0):
            b = combustion.jet_cache(c, 30, 1, 0, 20)[0]
            self.assertTrue(all(q[-1] == 0 for q in combustion.exhaust(c, 30, 22)))
        self.assertGreater(np.mean(b[:, -1, 1] - a[:, -1, 1]), 0)
        events = np.array(list(combustion.exhaust(c, 30, 22)))
        self.assertTrue(np.all(events[:, -1] >= 0))
        self.assertGreater(events[:, -1].std(), 0.01)

    def test_bounds_and_seek(self):
        for kwargs in (
            {"resolution": 0},
            {"resolution": 64.5},
            {"steps": 96},
            {"jet_turbulence": -1},
            {"ignition": 0},
            {"tail": 8},
        ):
            with self.assertRaises(ValueError):
                physics.validate(kwargs)
        paths, dust = self.paths("Crossette")
        self.paths("Strobe")
        replay, again = self.paths("Crossette")
        np.testing.assert_array_equal(paths[0].energy, replay[0].energy)
        np.testing.assert_array_equal(dust.points, again.points)
