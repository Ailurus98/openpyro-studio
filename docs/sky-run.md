# Sky Run | Combustion

Sky Run is a 25.37-second FPV flight at 1920 × 1080 and 30 fps. The flight shows 50 effects. Smiley remains available in the editor. The flight and stereo effects are generated from the same cue positions and timeline.

## Open the scene

Open `Sky-Run-Combustion.blend` in Blender 4.5 or 5.2. Switch to the flight camera and press F12 for a Cycles still. Solid view shows the geometry and bounds. Volume emission, illuminated smoke and reflections need rendered shading.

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
python tests/combustion_studies.py
python examples/render_sky_run.py --check
python examples/render_sky_run.py
```

The film pass samples seeded trajectories directly. It integrates a procedural 3D emission and absorption field for the jets, uses depth-dependent transmission through a moving smoke grid and projects each fragment across the camera shutter. Local heat shimmer, the valley lights, ripple reflections and optical processing are specific to this renderer. The Blender scene uses native volume shaders, lamps, Geometry Nodes and Cycles, so its frames differ. Neither renderer requires a fluid bake.

**Photographic** in the add-on enables the volumetric jets and timed fragments. **Detached embers** controls the fragment budget. **Designer** keeps a lighter flame mesh for interactive layout. Custom layers retain their original controls. Reopen a portable show to rebuild geometry created by an older version.


## Inspecting combustion

`Combustion-Studies.mp4` isolates a gold chrysanthemum, a willow and a red peony on black. The left view shows the full cue at normal speed. The middle view shows the opening quarter of the cue at quarter speed. The right view tracks a bright star at quarter speed starting 14% into the cue. Smoke and scenery are disabled for these studies.

Sky Run uses 384 integration steps per cue. Long primary trajectories use additional substeps to maintain 120 Hz up to a limit of 1024 steps. The cache still stores 65 positions per primary. Fragments store six positions and can shed smaller grains at the third position. The willow uses up to 456 candidates per star within its 80,000 fragment limit.

## Checking renderer optimizations

Run the first command before editing the renderer and the second after editing. Use the same machine and Python environment for both.

```sh
python benchmarks/sky_physics.py dist/reference
python benchmarks/sky_physics.py dist/candidate --compare dist/reference
```

The comparison checks settings, particle counts, smoke deposits and every decoded pixel in 12 sampled frames. It exits with an error on a mismatch. Timing changes are informational. Negative percentages indicate less time or memory used.

On one Windows run at 1920 × 1080, cache construction fell from 10.23 to 4.56 seconds, sampled rendering from 11.21 to 8.83 seconds and peak working set from 396.0 to 359.3 MiB. All 12 frames matched exactly. These measurements cover the standalone film renderer and do not predict full-film or Blender render times.

### Python renderer and Blender mesh measurements

This pass used the same native trajectory, ember and brightness functions on both sides. Three runs per build alternated the order of the two versions. Each process warmed frames 21 and 533 before measuring the same twelve 1920 × 1080 frames. The table shows Windows medians.

| Measurement | Before | After |
| --- | ---: | ---: |
| Sky Run cache construction | 1.349 s | 1.140 s |
| Twelve frames, excluding PNG writes | 6.749 s | 5.117 s |
| Four opening flame frames | 3.605 s | 2.953 s |
| Eight remaining frames | 3.144 s | 2.156 s |
| Process CPU time including PNG output | 46.36 s | 36.41 s |
| Peak working set with compiled functions cached | 359.5 MiB | 362.4 MiB |

All twelve frames matched pixel for pixel. Harbor Lights frames 5, 181 and 207 also matched, including a second visit to frame 181 after seeking. New Numba compilation can temporarily increase memory use. The same measurements do not establish a full-film encoding speedup.

The film pass reuses HDR buffers per rendering thread, computes flame parameters by height and limits smoke shading to cells that can contribute to the image. Blender uses sparse guide sampling for ballistic motion and packs curve attributes into contiguous NumPy arrays. In Blender 5.2.5, the vertex coordinates, edges and spark attributes matched the earlier build for all 51 Designer effects.
