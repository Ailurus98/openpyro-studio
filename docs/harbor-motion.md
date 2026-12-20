# OpenPyro Studio 0.7.5 · Harbor Lights

[Download the extension, trailer and editable show](https://github.com/Ailurus98/openpyro-studio/releases/tag/v0.7.5). **Harbor-Lights.mp4** is the full seven-second CPU film at 1920 × 1080 and 48 fps. **Harbor-Lights-Before-After.mp4** stacks matching crops of the first 248 frames. The top shows the 0.7.4 render. The bottom shows the new motion, burnout and highlight response. The trailer adds a flight camera, preset previews, a graphic of the 57 cue strips and a separate score.

## Check the shot

| Frame | What to look for |
| --- | --- |
| 5–8 | The first break has a short warm-white pulse. The launch tip decelerates toward the break. |
| 25–61 | The lower parts of the expanding shells start descending while the outer points slow down. |
| 85 | High gold and pearl bursts contribute to the water. Some smaller stars are already cooling. |
| 117–181 | The sparse Spider arms open among the canopies. Earlier smoke catches light from later bursts. |
| 193–217 | Follow a single falling gold arc. The connected streak and the loose embers have different lifetimes. |
| 250–336 | The last stars have gone out. The environment remains visible under drifting smoke. |

## Edit in Blender

In Blender 4.5 or 5.2, choose **Edit → Preferences → Get Extensions → Install from Disk** and select **openpyro_studio-0.7.5.zip**. Open **Harbor-Lights.blend** at frame 181. The native scene uses Geometry Nodes, animated lights, procedural volumes and Cycles. The saved scene uses 32 samples in Cinema.

Use **N → OpenPyro**. Adjust **Gravity**, **Air drag** and **Ember lifetime** per cue. **Trail drift** feeds wind into the solver. **Air turbulence** changes the strength of the eddies. **Detached embers** adds detail in Photographic mode. Keep each cue's seed fixed for repeatable playback.

When rebuilding the show from source, try **Spark variation** at 0 and then at the show's 0.91. At frame 25, compare the spacing and speeds of the Dahlia stars. At frame 85, look for a small ignition point surrounded by colored spokes. Around frame 207, follow the gold Kamuro trails. Wider strands hold more momentum as they descend. Fine sparks follow the air more closely. Some trails sputter and release a cluster of short-lived embers near the end of their burn. These clusters use part of the existing **Detached embers** budget.

For older shows, reopen the .opyro archive to rebuild generated geometry. A saved .blend keeps the old node graphs. To preserve a custom set, work on a copy and apply Designer followed by Photographic using **Apply atmosphere and lens**. This regenerates the modeled aerial cues and can replace manual edits on those objects.

## Model and limits

Peony, Dahlia, Pistil, Spider, Chrysanthemum, Willow, Palm, Kamuro, Brocade Rain and Brocade Crown use 128 integration steps per cue. The solver splits gravity around a quadratic drag step relative to the air. A normalized mass curve leaves a finite residue. The layout preserves the designer's center and timing. The spherical families use a jittered Fibonacci distribution and seeded gaps, impulse variation and direction bias. Sparse branches, spherical shells and upper canopies keep separate profiles. The timing, mass, heat and distance scales are artistic controls.

A local 13 × 13 × 13 velocity grid receives momentum from decelerating primary stars. Subsequent steps sample that wake. Each burst has its own grid. Neighboring bursts share an ambient wind and curl field. In the film, smoke left by a star inherits some of its velocity. Thermal rise, outward expansion and rolling eddies are procedural approximations. There is no global pressure solve, full cross-burst fluid feedback or calibrated combustion model.

The CPU film integrates cubic curves with subpixel line sampling. It combines a three-band approximation of incandescent light with the selected colors. Smoke uses optical-depth attenuation, shadow samples and a forward-biased scattering phase function. A separate angular HDR buffer receives star, streak and ember energy even above the camera crop. Ripple normals, Fresnel and two GGX roughness bands spread that energy across the river. The angular buffer approximates visible azimuths and does not trace every water ray.

Cycles uses a Blackbody shader, hollow smoke volumes and five moving glossy light samples per waterfront burst. Their locations and strengths follow the star groups. They supplement reflections from the actual geometry. Changing particle counts invalidate mesh vertex correspondence, so the streaks carry the motion and deformation blur is disabled on the generated trail meshes. Camera motion blur remains available. Fine trails, reflections and scattering differ from the separate CPU film.

## Rebuild the film

In the repository root or the kit's source folder, install NumPy, OpenCV and Numba. Put FFmpeg with libx264 on the executable path and use a fresh output name.

```sh
python examples/render_harbor_lights.py waterfront.mp4 --show "examples/Harbor Lights.opyro"
```
