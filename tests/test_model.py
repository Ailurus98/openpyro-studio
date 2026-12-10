import unittest
from copy import deepcopy
from openpyro import model
from openpyro.paths import strokes


class ModelTests(unittest.TestCase):
    def test_all_families_seeded(self):
        for kind in set(model.KINDS).difference(model.FLAMES):
            self.assertEqual(list(strokes(kind, 12)), list(strokes(kind, 12)))
            self.assertNotEqual(list(strokes(kind, 12)), list(strokes(kind, 13)))

    def test_legacy_width(self):
        show = model.project()
        old = model.cue()
        del old["width"]
        show["cues"].append(old)
        new = model.validate(show)
        self.assertEqual(new["cues"][0]["width"], 0.85)
        self.assertNotIn("width", old)
        with self.assertRaises(ValueError):
            model.change(new, [old["id"]], {"width": -1})

    def test_bounds(self):
        for patch in (
            {"duration": True},
            {"x": float("nan")},
            {"track": 0},
            {"color": "orange"},
            {"seed": -1},
            {"start": 21599},
        ):
            p = model.project()
            p["cues"] = [model.cue(**patch)]
            with self.assertRaises(ValueError):
                model.validate(p)

    def test_touching_intervals_and_layers(self):
        p = model.project()
        p["cues"] = [
            model.cue(start=1),
            model.cue(start=57),
            model.cue(start=1, track=2),
        ]
        model.validate(p)
        p["cues"][1]["start"] = 56
        with self.assertRaisesRegex(ValueError, "overlap"):
            model.validate(p)

    def test_duplicate(self):
        p = model.project()
        p["cues"] = [model.cue()]
        orig = deepcopy(p["cues"][0])
        model.change(p, [orig["id"]], {}, True)
        self.assertEqual(orig, p["cues"][0])
        self.assertNotEqual(orig["id"], p["cues"][1]["id"])
        self.assertEqual(57, p["cues"][1]["start"])

    def test_v1_migration(self):
        old = model.project()
        old["version"] = 1
        for key in ("audio_start", "wind", "smoke"):
            del old[key]
        upgraded = model.validate(old)
        self.assertEqual(upgraded["version"], 2)
        self.assertEqual(upgraded["audio_start"], 1)
        self.assertEqual(old["version"], 1)

    def test_reject_unknown_schema(self):
        p = model.project()
        p["version"] = 999
        with self.assertRaises(ValueError):
            model.validate(p)
