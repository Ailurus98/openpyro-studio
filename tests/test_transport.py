"""Regression cases for aerial motion and the optional CPU film pass."""

from importlib.util import find_spec
from unittest import TestCase, skipUnless

import numpy as np

from openpyro import simulation, transport


class TransportTests(TestCase):
    def test_small_and_large_wind_batches_agree(self):
        positions = np.random.default_rng(283).normal(size=(1031, 3))
        times = np.linspace(0, 3, len(positions))
        expected = transport.curl(positions, times)
        for size in (1, 65, 1024):
            np.testing.assert_allclose(
                transport.curl(positions[:size], times[:size]), expected[:size], atol=1e-12
            )
        np.testing.assert_allclose(transport.curl(positions[0], 0), expected[0])

    def test_shell_scatter(self):
        def launch(variation):
            stars = simulation.animate("Dahlia", 231, variation=variation)
            starts = np.array([s.points[1] for s in stars if not s.birth])
            speeds = np.linalg.norm(starts, axis=1)
            rays = starts / speeds[:, None]
            spacing = np.linalg.norm(rays[:, None] - rays[None, :], axis=2)
            np.fill_diagonal(spacing, np.inf)
            return speeds.std() / speeds.mean(), spacing.min(axis=1)

        regular, even = launch(0)
        varied, clustered = launch(0.91)
        self.assertLess(regular, 0.01)
        self.assertGreater(varied, 0.11)
        self.assertLess(len(clustered), len(even))
        self.assertLess(np.percentile(clustered, 10), 0.6 * np.median(even))

    def test_canopy_weight_and_burnout(self):
        for kind in ("Willow", "Kamuro"):
            with self.subTest(kind=kind):
                stars = simulation.animate(kind, 231, variation=0.91)
                live = [s for s in stars if not s.birth and s.life > 0.8]
                width = np.array([s.width for s in live])
                drop = np.array([s.points[39][2] - s.points[50][2] for s in live])
                self.assertGreater(drop[width > 1.3].mean(), drop[width < 0.8].mean())
                # A subset of the dying stars flare back up after a dark knot.
                glints = 0
                for star in live:
                    late = np.asarray(star.energy)[int(0.75 * star.life * 64) :]
                    glints += np.any((late[1:] > 4 * late[:-1]) & (late[1:] > 0.1))
                self.assertGreater(glints, len(live) // 3)
                self.assertLess(glints, len(live))

    def test_relative_drag_and_mass(self):
        initial = np.array([[4.0, 0.0, 0.0]])
        wind = np.array([[1.0, 0.0, 0.0]])
        np.testing.assert_allclose(
            transport.relax(initial, wind, 1.0, 1.0), [[1.75, 0.0, 0.0]]
        )
        np.testing.assert_allclose(
            transport.relax(initial, initial, 10.0, 1.0), initial
        )
        mass = transport.mass_fraction(np.linspace(0, 1, 32))
        self.assertTrue(np.all(np.diff(mass) < 0))
        self.assertGreater(mass[-1], 0)
        self.assertLess(transport.relax(initial, wind, 1 / mass[-1], 1.0)[0, 0], 1.75)

    def test_free_fall(self):
        pts = transport.solve(
            [[1.0, 0.0, 1.0]], [0.0], [3.0], [1.0], (0, 0, 0), 4, 2, 0, 0
        )[0]
        t = np.linspace(0, 1, 65)
        np.testing.assert_allclose(pts[:, 2], t - 1.5 * t * t)
        np.testing.assert_allclose(pts[:, 0], t)

    def test_air_and_sag(self):
        for kind in ("Peony", "Willow", "Pistil", "Brocade Rain"):
            with self.subTest(kind=kind):

                def tracks(wind, kind=kind):
                    return np.array(
                        [
                            s.points
                            for s in simulation.animate(kind, 231, wind=wind)
                            if not s.birth
                        ]
                    )

                a, b = tracks(-0.4), tracks(0.4)
                self.assertGreater((b[:, 45, 0] - a[:, 45, 0]).mean(), 0.1)
                self.assertLess((a[:, 48, 2] - a[:, 32, 2]).mean(), -0.085)
                self.assertTrue(np.isfinite(a).all())

    def test_launch_slowdown(self):
        end = (2, 3, 10)
        path, _ = simulation.ascent(end, 321)
        self.assertEqual(path[-1], end)
        rise = np.diff(np.asarray(path)[:, 2])
        self.assertTrue((rise > 0).all())
        self.assertLess(rise[-1], 0.08 * rise[0])


@skipUnless(find_spec("numba") and find_spec("cv2"), "Optional film dependencies")
class FilmTests(TestCase):
    def test_highlights_match_float32_response(self):
        from examples import film

        buf = np.random.default_rng(12).uniform(0, 24, (18, 23, 3)).astype("f")
        buf[0, :3] = [[0, 0, 0], [0.1, 0.39, 0.1], [0.4, 0.3, 0.2]]
        peak = buf.max(axis=2, keepdims=True)
        gain = (peak - 0.39).clip(0) / (peak + 0.01) / (1 + peak / 12) ** 0.9
        np.testing.assert_allclose(film.highlights(buf), buf * gain, rtol=3e-7)
        np.testing.assert_array_equal(film.bloom(buf, 0, {}), np.zeros_like(buf))

    def test_highlight_rolloff(self):
        from examples import film

        hdr = np.zeros((film.H, film.W, 3), "f")
        hdr[540, 959:962] = [(8, 6, 3), (32, 24, 12), (970, 912, 815)]
        bgr = film.develop(hdr, 1, 5, 0.54, 0, hdr[:, :, 0])
        edge, bright, core = bgr[540, 959:962].astype(int)
        self.assertTrue(np.all(edge < bright))
        self.assertTrue(np.all(bright < core))
        self.assertGreater(bright[2] - bright[0], 20)
        self.assertGreater(core.min(), 240)

    def test_reflection_above_frame(self):
        from examples import film_city as city
        from openpyro import model

        camera = city.camera(0, model.project())
        high = (0.0, 0.0, 18.0)
        self.assertLess(city.project(high, camera)[1], 0)
        sky = np.zeros((city.BINS, city.W, 3), "f")
        city.radiance(sky, camera, *high, 1.0, 0.5, 0.1, 90.0)
        water = np.zeros((city.H, city.W, 3), "f")
        city.water(water, camera, 1.0, 0.0, atlas=sky)
        self.assertGreater(water[-170:, 850:1070, 0].max(), 0.002)
        self.assertGreater(
            water[-170:, 850:1070, 0].max(), water[-170:, 850:1070, 2].max()
        )

    def test_streak_and_cooling(self):
        from examples import film

        buf = np.zeros((film.H, film.W, 3), "f")
        film.segment(buf, -500, 100, 3000, 100, 1.0, 1.0, 1.0, 3500.0, 0.5)
        self.assertTrue((buf[100, 2:-3, 0] > 0.75).all())
        red, green, blue = film.incandescent(1500.0)
        self.assertGreater(red, green)
        self.assertGreater(green, blue)
        self.assertGreater(film.incandescent(5200.0)[2], blue)
