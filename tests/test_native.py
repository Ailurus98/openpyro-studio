"""Cross-backend parity, including events between recorded trajectory samples."""

from unittest import TestCase, skipUnless
from unittest.mock import patch

import numpy as np

from openpyro import native, physics, transport


@skipUnless(native.solver is not None, "Build the optional Rust transport library")
class NativeTransportTests(TestCase):
    def test_parity(self):
        rng = np.random.default_rng(221)
        n = 123
        args = (
            rng.normal(size=(n, 3)) * 3,
            rng.uniform(0.1, 2.0, n),
            rng.uniform(0.2, 4, n),
            rng.uniform(0.3, 1.2, n),
            (-3, 2, 5), 3.7, 4.8, -0.5, 1.25,
        )
        options = dict(
            onset=rng.uniform(0, 0.15, n),
            source=rng.normal(size=(n, 3)) * 0.02,
            epoch=3.7,
        )
        with physics.configure(direction=-63, gust=0.7, shear=0.09):
            for steps, kwargs in (
                (64, {}),
                (128, dict(options, carry=False)),
                (384, dict(options, split=rng.uniform(0.25, 0.7, n),
                           impulse=rng.normal(size=(n, 3)))),
                (1024, options),
            ):
                with self.subTest(steps=steps):
                    with patch.object(native, "solver", None):
                        reference = transport.solve(*args, steps=steps, **kwargs)
                    actual = transport.solve(*args, steps=steps, **kwargs)
                    np.testing.assert_allclose(actual, reference, rtol=1e-11, atol=1e-11)
                    np.testing.assert_array_equal(actual, transport.solve(*args, steps=steps, **kwargs))

    @skipUnless(native.burn is not None, "Rust burn kernel unavailable")
    def test_star_light_and_heat(self):
        from openpyro import simulation

        for kind in simulation.PROFILES:
            with self.subTest(kind=kind):
                with patch.object(native, "burn", None):
                    expected = list(simulation.animate(kind, 297, physical=True))
                actual = list(simulation.animate(kind, 297, physical=True))
                self.assertEqual(len(actual), len(expected))
                for prop in ("energy", "heat"):
                    np.testing.assert_allclose(
                        [getattr(s, prop) for s in actual],
                        [getattr(s, prop) for s in expected],
                        rtol=1e-12, atol=1e-12,
                    )

    @skipUnless(native.grains is not None, "Rust grain kernel unavailable")
    def test_grain_branches_and_wind(self):
        from openpyro import embers, model

        def particles(kind):
            cue = model.cue(kind, start=123, duration=95, seed=412)
            with physics.configure(direction=76, shear=0.07, gust=0.85, per_parent=500):
                return embers.trails(cue, 0.94, 0.75, 0.9, -0.62, 30)[1]

        for kind in ("Peony", "Willow", "Chrysanthemum", "Fountain"):
            with self.subTest(kind=kind):
                with patch.object(native, "grains", None):
                    expected = particles(kind)
                actual = particles(kind)
                if kind == "Willow":
                    self.assertGreater(len(actual.points), 4096)
                for baseline, candidate, repeated in zip(expected, actual, particles(kind)):
                    np.testing.assert_allclose(candidate, baseline, rtol=1e-6, atol=1e-7)
                    np.testing.assert_array_equal(candidate, repeated)
