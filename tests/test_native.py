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
