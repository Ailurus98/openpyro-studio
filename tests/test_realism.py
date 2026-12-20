"""Deterministic motion, archive compatibility and the editable film example."""

import json
import math
from pathlib import Path
from unittest import TestCase
from zipfile import ZipFile

from openpyro import model, optics, simulation


class StrokeTests(TestCase):
    def test_independent_motion(self):
        for kind in simulation.PROFILES:
            with self.subTest(kind=kind):
                paths = list(simulation.animate(kind, 47))
                self.assertEqual(paths, list(simulation.animate(kind, 47)))
                self.assertNotEqual(paths[0], next(simulation.animate(kind, 48)))
                main = [s for s in paths if not s.birth]
                self.assertGreater(len({s.width for s in main}), 2)
                self.assertGreater(len({s.life for s in main}), 2)
                self.assertGreater(len({s.tail for s in main}), 2)
                self.assertGreater(max(s.points[22][1] for s in main), 0)
                self.assertLess(min(s.points[22][1] for s in main), 0)
                for s in main:
                    self.assertEqual(len(s.points), 65)
                    self.assertEqual(s.points[0], (0, 0, 0))
                    self.assertTrue(
                        all(math.isfinite(v) for pt in s.points for v in pt)
                    )
                    self.assertGreater(s.energy[0], 0)
                    self.assertEqual(s.energy[-1], 0)
                    self.assertTrue(
                        all(v == 0 for v in s.energy[math.ceil(s.life * 64) :])
                    )
                    self.assertEqual(s.heat, sorted(s.heat))

    def test_art_directable_curves(self):
        def path(**overrides):
            return next(simulation.animate("Willow", 42, turbulence=0, **overrides))

        base = path()
        self.assertLess(base.points[-1][2], path(gravity=0).points[-1][2])
        self.assertGreater(
            math.hypot(*base.points[42][:2]), math.hypot(*path(drag=2).points[42][:2])
        )
        self.assertAlmostEqual(path(lifetime=0.5).life, 0.5 * base.life, delta=0.06)
        self.assertEqual(path(variation=0).width, 1)
        self.assertGreater(
            simulation.PROFILES["Willow"].tail, simulation.PROFILES["Peony"].tail
        )
        for cinder in [s for s in simulation.animate("Kamuro", 47) if s.birth]:
            self.assertTrue(
                all(v == 0 for v in cinder.energy[: 1 + int(cinder.birth * 64)])
            )
            self.assertGreater(max(cinder.energy), 0)

    def test_platform_endpoints(self):
        center = (9.5, -2, 12.4)
        points, duration = simulation.ascent(center, 89)
        self.assertEqual(points[0], (simulation.platform(center[0]), 0, 0.18))
        self.assertEqual(points[-1], center)
        self.assertGreater(duration, 0)
        self.assertEqual((points, duration), simulation.ascent(center, 89))


class ArchiveTests(TestCase):
    def test_legacy_and_validation(self):
        legacy = {k: v for k, v in model.project().items() if k not in optics.DEFAULTS}
        self.assertEqual(model.validate(legacy), model.project())
        for key, (_, _, low, high) in optics.CONTROLS.items():
            for v in (float("nan"), low - 1, high + 1):
                with self.subTest(key=key, v=v), self.assertRaises(ValueError):
                    model.validate({**legacy, key: v})
        with self.assertRaises(ValueError):
            model.validate(dict(legacy, view_mode="Unknown"))
        with self.assertRaises(ValueError):
            model.validate(dict(legacy, cues=[model.cue(track=optics.TRACKS + 1)]))

    def test_harbor_lights(self):
        from examples.render_harbor_lights import project

        archive = (
            Path(__file__).resolve().parents[1] / "examples" / "Harbor Lights.opyro"
        )
        with ZipFile(archive) as z:
            p = model.validate(json.loads(z.read("project.json")))
        self.assertEqual(p, project())
        self.assertEqual((p["camera"], p["view_mode"]), ("Waterfront", "Photographic"))
        self.assertEqual((len(p["cues"]), p["fps"], p["minimum_end"]), (57, 48, 336))
        self.assertTrue(all(c["kind"] in simulation.PROFILES for c in p["cues"]))
        self.assertGreater(max(c["track"] for c in p["cues"]), 16)
        last = max(c["start"] + c["duration"] - 1 for c in p["cues"])
        self.assertGreater(p["minimum_end"] - last, p["fps"])
        self.assertGreater(p["afterglow"] * p["fps"], p["minimum_end"] - last)
