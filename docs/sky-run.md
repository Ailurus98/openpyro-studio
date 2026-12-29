# Sky Run | Embers

Sky Run is a 22.87-second FPV flight at 1920 × 1080 and 30 fps. The 51 built-in effects appear once each. The flight and stereo effects are generated from the same cue positions and timeline.

## Open the scene

Open `Sky-Run-Embers.blend` in Blender 4.5 or 5.2. Switch to the flight camera and press F12 for a Cycles still. Solid view shows the geometry and bounds. Volume emission, illuminated smoke and reflections need rendered shading.

To edit the cues, use **Preferences → Get Extensions → Install from Disk** and choose the OpenPyro add-on ZIP. In the 3D Viewport, press **N** and open **OpenPyro**. The portable `.opyro` archive carries the cues, environment settings and audio. Keep the `.blend` for the custom flight camera, ground and keyframes. The soundtrack is a baked stereo mix. Regenerate it if you change the timing.

| Frame | What to inspect |
| --- | --- |
| 25 | The two jets have different ignition times, fuel envelopes and detached embers. Light falls across the ground. |
| 64 | The red ring opens behind smoke from the preceding fan. |
| 390 | The heart is recognizable before its stars drift apart and extinguish. |
| 520–533 | A white chrysanthemum lights older smoke. The outer shell overtakes the smaller fragments. |
| 625–662 | The central Nishiki Kamuro releases independently cooling grains during descent. |

## Rebuild from the repository root

Use Blender's Python for the native scene and a separate Python environment for the CPU film renderer. Each command writes to `dist`. Repeated runs replace the generated files with the same names.

```sh
blender -b --factory-startup --python-exit-code 1 -P examples/sky_run.py
python -m pip install numpy numba opencv-python imageio-ffmpeg
python examples/render_sky_run.py --frame 25 533 625
python examples/render_sky_run.py --check
python examples/render_sky_run.py
```

The film pass samples seeded trajectories directly. It integrates a procedural 3D emission and absorption field for the jets, uses depth-dependent transmission through a moving smoke grid and projects each fragment across the camera shutter. Local heat shimmer, the valley lights, ripple reflections and optical processing are specific to this renderer. The Blender scene uses native volume shaders, lamps, Geometry Nodes and Cycles, so its frames differ. Neither renderer requires a fluid bake.

**Photographic** in the add-on enables the volumetric jets and timed fragments. **Detached embers** controls the fragment budget. **Designer** keeps a lighter flame mesh for interactive layout. Custom layers retain their original controls. Reopen a portable show to rebuild geometry created by an older version.
