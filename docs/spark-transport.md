# OpenPyro 0.7.2 · Detached embers

Watch **Harbor-Flight-Comparison.mp4** around 3 seconds. The left half shows 0.7.1 and the right half shows 0.7.2. Each half crops the same central 960 × 1080 pixels at the original scale. The 57 cues and camera path match. Shutter, exposure, glow, smoke and spark rendering also changed, so the comparison shows the combined update.

## Try it in Blender

1. Unpack the kit. In Blender 4.5 or 5.2, open **Edit → Preferences → Get Extensions → Install from Disk** and select the inner `openpyro_studio-0.7.2.zip`. No GPU or companion process is required.
2. Open **Silver-Drift.blend** at frame 165 for a view of the smoke between two overlapping bursts. Scrub to 288 to see the remaining smoke. **Harbor-Flight-Embers.blend** starts at frame 146 in the flight camera. The portable Harbor Lights show has a different, longer waterfront view.
3. Press **N** in the 3D Viewport and open **OpenPyro**. In **Photographic**, change **Detached embers**, then click **Apply atmosphere and lens**. Keep **Cinema smoke** on and apply **Cinema** quality for a native Cycles still. The solid viewport only shows the geometry.
4. Try 0.2 for faster scrubbing and 0.85 for a detailed render. Raising a positive value adds sparks while preserving the existing set. Zero or **Designer** uses the lighter paths. **Spark variation** changes the bright patches and early extinctions. **Air turbulence** bends nearby paths together. Keep each cue's **Variation** seed to reproduce its behavior.

These controls affect Peony, Dahlia, Pistil, Chrysanthemum, Spider, Palm, Willow and Kamuro. The other presets and custom layers retain their existing motion. MCP clients can pass `ember_density` from 0 to 1 through `configure_environment` with `view_mode` set to `Photographic`.

Existing .blend files keep their saved geometry. Open an .opyro archive in 0.7.2 to rebuild it. To keep a custom scene, work on a copy and apply Designer followed by Photographic. This regenerates effect geometry and can replace hand edits to those objects.

## What the footage showed

- In [Kintai 2025](https://www.dvidshub.net/video/976294/kintai-fireworks-sights-and-sounds-iwakuni-japan-2025) at 19–24 seconds, individual colored points disappear at different times. Bright white spokes break into small patches of falling light. Follow one spoke from the center to see the separation.
- In the [2025 Friendship Festival recording](https://www.dvidshub.net/video/963193/japanese-american-friendship-festival-2025-fireworks-display) at 3–6 and 12–14 seconds, the bright opening gives way to a much sparser set of glints. Intervening smoke becomes visible under subsequent flashes.
- The [2019 Kintai waterfront view](https://www.dvidshub.net/video/701218/kintai-firework-festival-lights-up-sky-iwakuni-community-b-roll) at 24–44 seconds gives a wider reference for the changing light on the water.

The footage served as a visual reference. All imagery in the examples is generated. The motion and exposure parameters are artistic estimates.

## From graphics research to the renderer

The most useful model for the trail problem came from William T. Reeves, [Particle Systems — A Technique for Modeling a Class of Fuzzy Objects](https://graphics.stanford.edu/courses/cs448-01-spring/papers/reeves.pdf), 1983. The hierarchy lets a moving particle shed smaller particles. OpenPyro samples a 65-point trajectory at irregular times within the cue. Each child starts at the interpolated position, inherits part of the velocity and gets a six-point curve with its own drag, fall, brightness peak and cooling time. The original cue still determines the overall shape and timing. [Fireworks controller](https://onlinelibrary.wiley.com/doi/10.1002/cav.287) offers a related approach to adding detail around a controlled shape. OpenPyro retains its existing guides and does not implement that paper's inverse solver.

The flow field adapts Bridson, Hourihan and Nordenstam's [Curl-Noise for Procedural Fluid Flow](https://www.cs.ubc.ca/~rbridson/docs/bridson-siggraph2007-curlnoise.pdf), 2007. In `openpyro/embers.py`, twelve waves span three spatial scales. The velocity of each wave is perpendicular to its wave vector. This keeps the field divergence-free and lets neighboring sparks share local motion. Seeds select the same trajectories on forward and backward seeks. The test suite checks numerical divergence, finite lifetimes, interpolated births and reproducible detail levels.

## Two ways to render

**Blender** stores the trajectories together in one mesh per aerial cue. Geometry Nodes discard inactive fragments and trim each remaining spline using its own release and duration. Smoke volumes sample the local curl at creation and move using drivers. Cycles handles materials, volume lighting and reflections. The included Cycles PNG uses six samples for a quick full-resolution check. Denoising can soften fine sparks. The editable scenes retain their Cinema settings.

**The example videos** use a separate CPU renderer that shares the paths and motion data. It projects spark motion across the shutter using both camera poses, integrates smoke drift at intermediate times, estimates shadows and single scattering on a 3D grid, and approximates water reflections in screen space. These choices change the appearance of the trails, water and haze relative to Cycles. Neither path solves full fluid dynamics. The examples have no audio.

## Reproduce the examples

From the repository root or the kit's `source` folder, use Python with NumPy, Numba and OpenCV. Install FFmpeg with libx264 on the executable path. The Blender command uses Blender's own Python. Use a fresh output folder for each run.

```sh
python -m pip install numpy numba opencv-python
python examples/drone.py
python examples/render_harbor_lights.py dist/Silver-Drift.mp4 --show "examples/Silver Drift.opyro"
blender -b --factory-startup --python-exit-code 1 -P examples/drone.py
```

The drone script creates `dist` and writes a 250-frame flight. The Silver Drift script writes 288 frames. Both use 1920 × 1080 at 48 fps. The Blender command saves the native flight scene. For the slower show use **Open show** and select `examples/Silver Drift.opyro`.
