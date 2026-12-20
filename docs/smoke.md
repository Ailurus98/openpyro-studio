# OpenPyro 0.7.3 · Gradual smoke

## Watch the transition

**Smoke-Comparison.mp4** shows Silver Drift at half speed. The left side shows 0.7.2 and the right shows 0.7.3. Both views use the center 960 × 1080 pixels of each frame. Look at the first flash and the pair of overlapping bursts near the center. The full-width Silver Drift and Harbor Flight videos play at 48 fps. They use the CPU film renderer. The Blender scenes use native Cycles volumes, so lighting and fine detail differ.

## Open the updated scenes

Install the inner **openpyro_studio-0.7.3.zip** via **Edit → Preferences → Get Extensions → Install from Disk** in Blender 4.5 or 5.2. Open **Silver-Drift-Smoke.blend** or **Harbor-Flight-Smoke.blend**. Select **Cinema** quality, enable **Cinema smoke** and use **Render still** to see the volume lighting. Solid view shows the geometry only.

In Silver Drift the first flash occurs at frame 14. Compare frames 20, 34 and 52 to see the new smoke forming. At 165 the new burst lights older smoke and at 288 the smoke lingers after the last visible sparks.

## Update a saved show

Open the original .opyro archive in 0.7.3 to generate fresh volumes. A saved .blend retains its existing drivers. For a custom scene, work on a copy. In the OpenPyro sidebar switch between **Designer** and **Photographic**, choosing **Apply atmosphere and lens** after each change. Return to your original mode. This regenerates the eight main aerial families and can replace hand edits on those cue objects. For other presets, open the .opyro archive again.

## How the timing works

The flash still illuminates existing haze and launch trails immediately. Each new central volume drifts while it is optically thin. Its opacity starts rising after 85–150 milliseconds, with a smooth rise over another 480–680 milliseconds. The timings are artistic defaults, seeded per cue and measured in seconds. The film renderer spreads eight smaller releases over 154 milliseconds. Blender uses a single central volume per cue to keep the scene light. Both use separate timing for ascent trails and the smoke left behind moving stars.

Use **Smoke density** for the amount, **Smoke persistence** for the aftermath, and **Smoke drift** for movement. The controls do not alter cue timing. The smoke is procedural and can be scrubbed without baking.
