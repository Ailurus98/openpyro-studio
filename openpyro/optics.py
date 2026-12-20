"""Shared controls. Each float has a label, default, lower and upper bound."""

CONTROLS = {
    "ember_density": ("Detached embers", 0.85, 0, 1),
    "irregularity": ("Spark variation", 0.82, 0, 1),
    "turbulence": ("Air turbulence", 0.65, 0, 2),
    "afterglow": ("Smoke persistence (s)", 2.4, 0.25, 15),
    "humidity": ("Humidity", 0.38, 0, 1),
    "aerosol": ("Aerosol density", 0.3, 0, 1),
    "sky_glow": ("Urban sky glow", 0.32, 0, 1),
    "visibility": ("Visibility", 0.8, 0.1, 1),
    "cloud_cover": ("Cloud cover", 0.2, 0, 1),
    "lens_mm": ("Lens (mm, 0 = preset)", 0, 0, 150),
    "iso": ("Sensor ISO", 400, 50, 3200),
    "latitude": ("Highlight range (stops)", 5, 1, 10),
    "highlight_color": ("Highlight saturation", 0.54, 0, 1),
    "grain": ("Sensor noise", 0.18, 0, 1),
    "halation": ("Halation", 0.14, 0, 1),
    "diffraction": ("Diffraction", 0, 0, 1),
}
DEFAULTS = {"view_mode": "Designer", **{k: v[1] for k, v in CONTROLS.items()}}
MODES = ("Designer", "Photographic")
TRACKS = 48


def haze(p):
    return (0.22 + 0.6 * p["humidity"] + 0.9 * p["aerosol"]) / p["visibility"]


def waterfront(t):
    # Same dolly as the first Harbor Lights cut. Coast to a stop after the show.
    t = t if t <= 5 else 5 + (1 - 1 / (1 + t - 5))
    return (-1.2 + 0.48 * t, -31 + 0.28 * t, 2.65), 5.95, 1740
