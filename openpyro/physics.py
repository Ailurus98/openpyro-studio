"""Physical tuning for generated cue caches. No frame-dependent RNG."""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from math import isfinite
from types import MappingProxyType

# default, minimum, maximum
RANGES = {
    "ignition": (0.022, 0.002, 0.08),
    "separation": (1, 0.35, 1.6),
    "spin": (0.045, 0, 0.2),
    "jet_turbulence": (1, 0, 2),
    "resolution": (100, 48, 180),
    "breakup": (1, 0, 2),
    "buoyancy": (1, 0, 2),
    "cooling": (1, 0.25, 3),
    "scale": (1, 0.5, 2),
    "transition": (1, 0, 2),
    "mass_spread": (0.35, 0, 0.65),
    "speed_spread": (0.09, 0, 0.25),
    "life_spread": (0.22, 0, 0.4),
    "burn_spread": (0.32, 0, 0.6),
    "fragmentation": (1, 0, 1),
    "spark_life": (1, 0.2, 2),
    "residual": (1, 0, 2),
    "gust": (0.16, 0, 1),
    "direction": (0, -180, 180),
    "shear": (0.035, 0, 0.1),
    "diffusion": (1, 0.25, 3),
    "dissipation": (1, 0.25, 3),
    "radius_spread": (0.046, 0, 0.15),
    "thickness": (0.052, 0, 0.2),
    "delay": (0.025, 0, 0.08),
    "missing": (0.032, 0, 0.15),
    "regional": (0.045, 0, 0.15),
    "per_parent": (160, 1, 512),
    "per_effect": (32000, 1, 100000),
    "budget": (400000, 1, 2000000),
    "steps": (128, 64, 512),
    "tail": (0, 0, 6),
}
QUALITY = {
    "preview": (64, 0.35, 0.046),
    "high": (128, 1, 0.030),
    "cinematic": (256, 1, 0.021),
}
DEFAULTS = MappingProxyType({k: v[0] for k, v in RANGES.items()})
_context = ContextVar("pyro", default=None)


def options(kind=""):
    state = _context.get()
    if state is None:
        return DEFAULTS
    return state[0] | state[1].get(kind, {})


def allowance(kind):
    state = _context.get()
    return min(options(kind)["per_effect"], state[2] if state else RANGES["budget"][0])


def spend(n):
    state = _context.get()
    if state:
        state[2] = max(0, state[2] - n)


@contextmanager
def configure(quality="high", families=None, **changes):
    """One scope per show build. Family overrides are keyed by public kind."""
    if not isinstance(quality, str) or quality not in QUALITY:
        raise ValueError("Unknown simulation quality")
    if families is not None and not isinstance(families, dict):
        raise TypeError("Invalid family overrides")
    steps, density, spacing = QUALITY[quality]
    families = families or {}
    for group in (changes, *families.values()):
        if not isinstance(group, dict):
            raise TypeError("Invalid simulation options")
        for k, v in group.items():
            if k not in RANGES or type(v) not in (float, int):
                raise ValueError(k)
            if group is not changes and k in (
                "tail",
                "budget",
                "shear",
                "gust",
                "direction",
                "diffusion",
                "dissipation",
                "steps",
            ):
                raise ValueError("Global parameter: " + k)
            _, lo, hi = RANGES[k]
            if (
                not isfinite(v)
                or not lo <= v <= hi
                or (
                    k in ("resolution", "steps", "budget", "per_parent", "per_effect")
                    and type(v) is not int
                )
            ):
                raise ValueError(k)
            if k == "steps" and v % 64:
                raise ValueError(k)
    settings = {k: v[0] for k, v in RANGES.items()}
    settings.update(steps=steps, fragmentation=density, resolution=round(3 / spacing))
    settings.update(changes)
    token = _context.set([settings, families, settings["budget"], spacing])
    try:
        yield
    finally:
        _context.reset(token)


def spacing(kind=""):
    return 3 / options(kind)["resolution"]


def validate(settings):
    if not isinstance(settings, dict):
        raise ValueError("Expected physics settings")  # noqa: TRY004
    try:
        with configure(**settings):
            pass
    except (TypeError, OverflowError) as exc:
        raise ValueError("Invalid simulation settings") from exc


def show_scope(fn):
    @wraps(fn)
    def scoped(self, show, *args, **kwargs):
        if _context.get() is not None:
            return fn(self, show, *args, **kwargs)
        with configure(**show.get("physics", {})):
            return fn(self, show, *args, **kwargs)

    return scoped
