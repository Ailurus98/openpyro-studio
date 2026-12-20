# Harbor Lights

This guide describes the 0.7.1 kit. For the 0.7.2 flight, Silver Drift and updated rendering controls, see [Detached embers](spark-transport.md).

The seven-second show contains 57 editable cues at 48 fps. It keeps the original cue sequence, rounded to whole frames, and holds the view through frame 336. The final seconds show the sky after the sparks die out. There is no master fade.

## Open the show

Install `openpyro_studio-0.7.1.zip` from disk in Blender's extension preferences. Open **Harbor Lights.blend** in the kit to start at frame 184. To create the same show in another Blender file, choose **Open show** in the OpenPyro sidebar and select `Harbor Lights.opyro`. In the source tree this file lives in `examples/`.

| Frame | What to look for |
| --- | --- |
| 8 | Rising trails meet the first burst. Some climbs began before the opening frame. |
| 40 | Paired bursts share their timing and colors but have different densities and brightness. |
| 115 | Long gold trails curve down above the shorter colored bursts. |
| 153 | New flashes light older smoke. |
| 184 | The bridge and ripples catch light from the finale. |
| 275–336 | The smoke keeps drifting after the last visible sparks. |

## Work on a CPU

Use **Preview** while editing. Choose **Designer** for placement and **Photographic** for the lens and sky controls. Click **Apply atmosphere and lens** to commit changes. Apply the camera preset and quality separately. In **Cinema**, turn on **Cinema smoke** to see volumes. A dense frame can take minutes on a laptop. Try a single **Render still** with a lower resolution percentage before exporting a full movie.

**Spark variation** controls local gaps, speed, brightness, flicker and how quickly individual sparks go out. **Air turbulence** adds bends over time. **Trail drift** also carries smoke, while **Smoke drift** adds motion to the smoke alone. Increase **Smoke persistence** for a longer residual cloud. The timeline controls cue timing and location. Keeping the same **Variation** seed on a cue reproduces its motion.

The new simulation covers Dahlia, Peony, Chrysanthemum, Pistil, Spider, Willow, Kamuro and Palm. They use different drag, fall, cooling and trail profiles. Other presets and custom layers keep their own movement. **Waterfront** connects these eight effects to floating stages with a visible climb. Moving a strip moves its climb and smoke with it. Other cameras keep the burst without the climb.

**Lens** at zero uses the preset focal length. A nonzero value sets the focal length for the built-in camera. **Sensor ISO** scales exposure from a base of 400. **Motion blur shutter** is a fraction of one frame. Start with **Diffraction** at zero to keep the tips sharp. Change **Highlight saturation** to retain more color in bright cores.

## Two rendering paths

Blender's **Render still** and **Export video** use the native scene, camera, Geometry Nodes and compositor. Cycles traces reflections from animated water normals. No additional Python packages are needed. The saved scene uses the Cinema settings. The kit's Cycles still is a five-sample check at full resolution, so some fine detail is softened by denoising.

The silent MP4 uses an optional CPU renderer built for this night view. It reads the show archive and shares trajectories, camera motion and skyline layout with Blender. It integrates moving spark tips over the shutter, shades a 3D density grid with single scattering and shadow estimates, and approximates water reflections in screen space. The two paths differ in fine trails, lighting, water and smoke. Both use procedural smoke in artistic units. Neither predicts real-world visibility or solves fluid dynamics.

To reproduce the film pass, use the source tree with Python, NumPy, OpenCV, Numba and FFmpeg with libx264 on the executable path. From the source root (the kit's `source` folder), choose fresh output names and run either command.

```sh
python examples/render_harbor_lights.py waterfront.png --show "examples/Harbor Lights.opyro" --frame 184
python examples/render_harbor_lights.py waterfront.mp4 --show "examples/Harbor Lights.opyro"
```

The first run compiles CPU kernels. For your own edit, point `--show` at a saved Waterfront archive containing the supported eight families. This example renderer uses a fixed nighttime set at 1920 × 1080. Use Blender for other environments, custom scenery, materials, audio or other effect types.
