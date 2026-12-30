"""The photographic flight must survive arbitrary seeks and resampling."""

from importlib.util import find_spec
from unittest import TestCase, skipUnless

import numpy as np

from examples import sky_run
from openpyro import combustion, embers, model


class SkyRunTests(TestCase):
    def setUp(self):
        self.show = sky_run.project()

    @skipUnless(find_spec("numba"), "Optional film dependencies")
    def test_scattering_and_light_support(self):
        from examples import film_smoke as smoke

        grid = np.zeros((10, 12, 14), "f")
        grid[0, 0, 0] = 1
        grid[4, 6, 8] = 0.0004
        grid[-1, -1, -1] = 0.7
        grid[1, 3, 9] = 0.0001
        expected = np.zeros((5, 6, 7), bool)
        expected[0, 0, 0] = expected[-1, -1, -1] = True
        expected[1:3, 2:4, 3:5] = True
        mask = smoke.scattering_cells(grid)
        np.testing.assert_array_equal(mask, expected)
        nodes = np.zeros_like(mask)
        for i, j, k in np.argwhere(expected):
            nodes[i:i + 2, j:j + 2, k:k + 2] = True
        np.testing.assert_array_equal(smoke.lighting_nodes(mask), nodes)
        np.testing.assert_array_equal(mask, expected)

    @skipUnless(find_spec("numba") and find_spec("cv2"), "Optional film dependencies")
    def test_reused_bloom_buffers(self):
        from types import SimpleNamespace
        from examples import film

        rng = np.random.default_rng(85)
        hdr = rng.random((67, 95, 3), dtype="f") * 8
        buffers = SimpleNamespace(light=np.empty_like(hdr), scratch=np.empty_like(hdr))
        expected = film.bloom(hdr, 0.22, self.show)
        for amount in (0.22, 0, 0.22):
            result = film.bloom(hdr, amount, self.show, buffers)
            np.testing.assert_array_equal(result, expected if amount else np.zeros_like(hdr))

    @skipUnless(find_spec("numba") and find_spec("cv2"), "Optional film dependencies")
    def test_empty_space_skipping(self):
        from examples.film_fire import occupied_cells

        # Partial blocks and shared corners must cover every trilinear cell.
        grid = np.zeros((10, 19, 10), "f")
        grid[4, 8, 4] = 1
        grid[9, 18, 9] = 0.001
        expected = np.zeros((3, 5, 3), bool)
        expected[:2, 1:3, :2] = True
        expected[-1, -1, -1] = True
        np.testing.assert_array_equal(occupied_cells(grid), expected)

    def trails(self, kind):
        c = next(c for c in self.show["cues"] if c["kind"] == kind)
        args = [
            self.show[k]
            for k in ("irregularity", "turbulence", "ember_density", "wind", "fps")
        ]
        return embers.trails(c, *args)

    def test_flight(self):
        p = self.show
        self.assertEqual(p, sky_run.project())
        self.assertCountEqual(
            [c["kind"] for c in p["cues"]], set(model.KINDS) - {"Smiley"}
        )
        self.assertEqual(max(c["start"] + c["duration"] - 1 for c in p["cues"]), 761)
        for t in (0, 0.8, 17.3, 20.8, 22.8):
            _, axis, focal = sky_run.camera(t, p)
            np.testing.assert_allclose(axis @ axis.T, np.eye(3), atol=1e-12)
            self.assertGreater(focal, 600)

    def test_willow_branches(self):
        from openpyro import physics

        with physics.configure(**self.show["physics"]):
            _, dust = self.trails("Willow")
        self.assertGreater(len(dust.release), 35000)
        donors = {row.tobytes(): i for i, row in enumerate(dust.points[:, 2])}
        branches = [
            (k, donors[pt.tobytes()])
            for k, pt in enumerate(dust.points[:, 0])
            if pt.tobytes() in donors
        ]
        self.assertGreater(len(branches), 1000)
        children, parents = np.asarray(branches).T
        np.testing.assert_allclose(
            dust.release[children],
            dust.release[parents] + dust.duration[parents] * 2 / (embers.KNOTS - 1),
            atol=2e-7,
        )
        self.assertTrue(np.all(dust.radius[children] < dust.radius[parents]))
        self.assertTrue(np.all(dust.duration[children] < dust.duration[parents]))
        self.assertTrue(np.all(dust.energy[children, 0] < dust.energy[parents, 2]))

    def test_flame_lifecycle(self):
        for kind in model.FLAMES:

            def state(u, kind=kind):
                return combustion.jet(kind, 110, u)

            self.assertEqual(state(-0.01), state(1))
            self.assertGreater(state(0).flash, 0.9)
            self.assertEqual(state(0.05).flash, 0)
            self.assertGreater(state(0.25).front, state(0.06).front)
            self.assertEqual(state(0.35).base, 0)
            self.assertGreater(state(0.84).base, 0.3)
            self.assertLess(state(0.96).fuel, 0.10)
            self.assertNotEqual(state(0.36), combustion.jet(kind, 112, 0.36))

    def test_fast_break_and_long_descent(self):
        paths, dust = self.trails("Chrysanthemum")
        xyz = np.asarray([s.points for s in paths])
        radius = np.median(np.linalg.norm(xyz - xyz.mean(axis=0), axis=2), axis=0)
        self.assertGreater(radius[2], 0.2 * radius.max())
        self.assertGreater(radius[11], 0.6 * radius.max())
        self.assertGreater(radius[32], 0.9 * radius.max())
        self.assertGreater(len(dust.release), 2000)
        self.assertTrue(any(s.life < 0.45 for s in paths))
        for kind in ("Willow", "Nishiki Kamuro"):
            paths, dust = self.trails(kind)
            self.assertGreaterEqual(len(paths), 150)
            self.assertGreater(len(dust.release), 4500)
            self.assertGreater(np.count_nonzero(dust.release > 0.6), 900)
            self.assertLess(np.median([p.tail for p in paths]), 0.075)
            self.assertLess(
                np.median([p.points[54, 2] - p.points[32, 2] for p in paths]), -0.2
            )

    def test_guides_deteriorate_after_formation(self):
        for kind in ("Pixel Heart", "Ring", "Butterfly"):
            paths, dust = self.trails(kind)
            motion = np.asarray([s.points for s in paths])
            self.assertGreater(motion[:, 31, 1].std(), motion[:, 10, 1].std())
            self.assertLess(motion[:, 43, 2].mean(), motion[:, 18, 2].mean())
            self.assertGreater(np.std([s.life for s in paths]), 0.06)
            self.assertTrue(np.all(dust.release + dust.duration <= 1.000001))
        fan, dust = self.trails("Gold Fan")
        self.assertGreater(len(dust.release), 1000)
        self.assertTrue(all(p.tail < 0.1 for p in fan))

    @skipUnless(find_spec("numba") and find_spec("cv2"), "Optional film dependencies")
    def test_fire_sampling_bounds(self):
        from examples.film_fire import smooth_coord

        # The Hermite weight rounds to one immediately below a lattice edge.
        # Leave room for the upper neighbor used by trilinear interpolation.
        for v in (-95.000000001, -1e-10, 0, 94.99999999999, 95.0):
            self.assertTrue(0 <= smooth_coord(v) < 95)

    @skipUnless(find_spec("numba"), "Optional film dependencies")
    def test_illuminated_smoke_on_moving_camera(self):
        from examples import film_smoke as smoke

        event = np.array([[0, 0, 55, 6, 1, 2, 0, 0, 0, 0, 0.2]], "f")
        cam = (
            np.array([0, 51, 6.6]),
            np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]]),
            900.0,
        )
        dark, trans = smoke.medium(event, 1, [], cam, self.show, flying=True)
        lit, again = smoke.medium(
            event, 1, [(0, 55, 6, 4, 0.3, 0.1, 20)], cam, self.show, flying=True
        )
        np.testing.assert_array_equal(trans, again)
        # Track the densest ray, since wind carries the plume off axis.
        y, x = np.unravel_index(np.argmin(trans[-1]), trans[-1].shape)
        self.assertLess(trans[-1, y, x], 0.5)
        self.assertEqual(trans[2, y, x], 1.0)
        self.assertTrue(np.all(np.diff(trans[:, y, x]) <= 0))
        self.assertGreater(lit[:, :, 0].max(), 3 * dark[:, :, 0].max())
