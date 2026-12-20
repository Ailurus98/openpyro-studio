# Release verification

## 0.7.5 · Aerial variation

On Windows with Blender 4.5.3 LTS the extension ZIP validated and all 32 tests passed, including live MCP and the CPU film tests. Native Blender, stage, graphics and waterfront checks passed. The rebuilt 57-cue scene reopened and evaluated through frame 336 and back to 181. The new tests cover launch spacing, weight-dependent descent, late glints, smaller fragments and highlight rolloff.

## 0.7.4 · Aerial motion and water

On Windows, the ZIP validated and installed on Blender 4.5.17 and 5.2.5 LTS. Each passed the native waterfront, graphics and animation checks plus 22 Python tests including live MCP. The three optional film tests were skipped in those isolated environments and passed separately with OpenCV and Numba installed. Cases include analytic free fall, drag in moving air, shell descent, ascent slowdown, continuous long streaks, reflection from a source above the image and timing of smoke formation.

Both builds evaluated the 57-cue scene, including a backwards seek to 181. The scene contains 216,620 detached embers over its duration. A seven-sample Cycles render of frame 85 was checked at full size. Both CPU film videos decoded for all 336 frames at 1920 × 1080 and 48 fps. The [guide](harbor-motion.md) describes the approximations.

## 0.7.3 · Gradual smoke

Blender 4.5.17 and 5.2.5 LTS validated the extension and passed the graphics and waterfront checks on Windows. The installed extension tests passed on both builds. The separate Numba test ran in the film environment. It checks the same deposition times at 24 and 48 fps, early extinction, gradual density, persistence, expiry and backward seeks.

Both Silver Drift and Harbor Flight were regenerated in 4.5 and reopened in 5.2. The camera and driver checks passed. [Smoke timing](smoke.md) describes how to inspect the transition.

## 0.7.2 · Detached embers

On Windows, Blender 4.5.17 and 5.2.5 LTS each validated and installed the extension in a disposable profile. Each passed 20 Python tests including the live MCP session. Blender checks covered the waterfront, graphics controls, animated geometry, frame seeking and video export. The new tests check the divergence of the velocity field, release positions, lifetimes, stable subsampling and controls.

Harbor Flight generated 199,259 secondary sparks across 57 cues. Silver Drift generated 61,083 across 13 cues. These are totals across the timeline. The flight scene passed camera pose, focal length and object driver checks at seven distinct frames on both builds. A glow edit kept the 250-frame flight active. Silver Drift retained smoke at frame 288 with no visible burst geometry. Blender 5.2 reports deprecation warnings for two Sequencer timing properties when opening the 4.5 scenes.

All three silent film outputs decoded fully at 1920 × 1080 and 48 fps. Harbor Flight and its comparison each have 250 frames and Silver Drift has 288. No blank or identical consecutive frames were detected. See [Detached embers](spark-transport.md) for the reference videos, papers and differences between Cycles and the CPU film renderer.

## 0.7.1 · Waterfront

On Windows, the extension ZIP validated and installed in disposable Blender 4.5.17 and 5.2.5 LTS profiles. Each build passed 16 Python tests including the live MCP round trip. Native checks covered preset animation, graphics controls, stage edits, custom effects, show review, switching between Designer and Photographic modes, moving climbs with their cue and seeking backward through smoke.

Both versions reopened the same 57-cue 4.5 file with all sampled object drivers valid. The first climb is visible at frame 4 and the first core at frame 5. At frame 336 the aerial and ascent meshes have no vertices, while smoke volumes still have nonzero density. A five-sample 1920 × 1080 Cycles check at frame 184 took about seven minutes on the test CPU. The separate CPU film pass produced 336 decodable frames at 1920 × 1080 and 48 fps.

The [Waterfront guide](waterfront.md) explains the differences between the native scene and the example video.

## 0.3.0 · Stage and visuals

Verified on Windows x64 with Blender 5.2.5 LTS and 4.5.17 LTS. Both builds validated the extension ZIP, installed it in disposable profiles, and passed eight unit and live MCP tests. The Blender checks covered all 17 effects, forward and backward seeks, visibility outside each cue, timeline moves, still rendering, and movie export with an audio offset.

`tests/stage_checks.py` reopened and round-tripped Afterglow (6 cues), Breakwater (47) and Neon (30). It checked cue counts on silent and scored HTML reports, trimmed 12 frames from each end of the music, and moved the source six frames. The second beat appeared at frame 19, or 0.750 seconds. The checks saved and reopened a custom stage collection, an animated artist camera and an edited side view.

The Breakwater comparison uses frame 118, 220 and 499 from the same archive on Blender 5.2.5. Both sets used Cycles, 800 × 450, ten samples and Cinema smoke. The v0.3 Cinema preset applies denoising. The low-sample comparison shows both material changes and the effect of that setting.

The Neon festival demo uses the normal `export_video` command on 5.2.5. Its six-second 24 fps render uses the front-of-house camera, 768 × 432, two Cycles samples, denoising, two light bounces and fourteen transparent bounces. The archive includes the original 120 BPM loop. The Blender scene in the distribution contains the packed soundtrack and three editable stage cameras.

## 0.2.0 local preview

The extension ZIP passed validation with Blender 5.2.5 LTS and 4.5.17 LTS on Windows. On each version, all seven unit and integration tests passed with a temporary extension install and live MCP client. The Blender checks exercised all 15 effects, camera changes, scene visibility, seeking, still rendering and video export. The 5.2.5 native Breakwater file was reopened and evaluated at frames 118, 220 and 499. The optional Breakwater film pass uses a separate renderer. Its output does not measure Blender viewport performance.

## 0.1.0 historical results

OpenPyro Studio 0.1.0 engineering preview. Local qualification completed on Windows x64 with Blender 5.2.5 LTS and 4.5.17 LTS. Both portable Blender distributions were checked against their published SHA-256 manifests.

| Check | Result |
| --- | --- |
| Extension packaging | Blender built the ZIP. Its extension tooling validated the manifest. Both Blender versions installed and activated the ZIP in disposable profiles. |
| Portable model and stdio integration | Seven unittest cases passed per LTS target. An official MCP client created a real Blender scene, added a Ring, changed it to a Willow, verified its timing, attempted a conflicting edit and tested the removal approval boundary. It imported an original test track, detected its tempo, generated cues, saved a show and reopened it. |
| Protocol distribution | Installed the companion wheel into a separate Python environment. Its console executable advertised 26 typed tools, eight resources and three prompts over stdio. The SDK version exercised was 2.3.0. |
| Geometry and editing | Both LTS branches evaluated all eleven families. The tests compared evaluated vertex data before and after backward seeks, checked that cues disappear outside their interval, moved a Sequencer strip and exercised undo, redo and collection placement. |
| Image and audio | Both branches passed rendered-frame checks for visible trails, a dark inactive frame and repeat-render agreement. Both encoded a short MP4 with a delayed test tone. The tests decoded the soundtrack and checked the leading silence and signal amplitude. |
| Windowed editor | In disposable windowed sessions on both branches, a GUI operator created a show and cue, duplicated a workspace, switched an editor to the Sequencer, started the bridge and exited cleanly. |
| Example delivery | Blender 5.2.5 rendered the Afterglow video at 1280 × 720, 24 fps, 128 frames. FFprobe identified H.264 and AAC. Independent FFmpeg decoding measured a nonzero audio peak of 8,496 in signed 16-bit PCM and bright pixels in the frame sampled at 1.46 seconds. |
| CI | The repository defines the Linux, macOS and Windows matrix. Remote runner results and interactive testing on macOS and Linux are outstanding. |

## Historical performance sample before 0.7.1

The benchmark builds 64 cues distributed across the eleven families, measures 30 individual Chrysanthemum path constructions, and seeks through 33 frames with dependency-graph updates. Local CPU was an Intel Core i7-1355U. Blender used six worker threads. Values below are from one run per release and exclude viewport drawing and disk encoding.

| Blender | Median path build | Build 64-cue scene | Median seek | Maximum seek |
| --- | ---: | ---: | ---: | ---: |
| 5.2.5 LTS | 1.92 ms | 0.299 s | 1.97 ms | 2.36 ms |
| 4.5.17 LTS | 2.02 ms | 0.291 s | 2.57 ms | 3.32 ms |

Rendering and animation evaluation use Blender's native engine. These measurements support shipping the Python implementation for this workload. A Rust extension would add OS and CPU architecture builds plus CPython ABI qualification. Audio spectral analysis already uses compiled NumPy operations. Serialization and local transport operate once per command. Reassess those components separately if profiling a representative large show identifies a bottleneck.

## Release limits

- The implemented envelope is 512 cues, 48 visual tracks and 21,600 frames. The measured workload was 64 cues. Sustained playback frame rate depends on the graphics hardware, materials and visible cue density.
- Tempo and section detection use a global pulse estimate and energy changes. Changing-tempo recordings, syncopation and quiet passages can need manual timing. A professional music corpus and reference-footage comparison remain outstanding.
- Rendering and analysis execute synchronously. The editor can remain busy while a long export finishes. MCP render calls wait up to 30 minutes. A timeout can occur after Blender has accepted a job.
- The portable show format carries authored cues, soundtrack, timing, camera preset and environment settings. Use a native Blender file for custom models, advanced mixer settings and manual node edits. Imported community presets use the same validated cue schema.
- The graphical smoke test exercises core workspace operations. Drag-and-drop ergonomics, external asset-library browsing, diverse GPUs, accessibility and sustained operator use still need broader hands-on qualification.
- The local bridge trusts processes running as the signed-in user. Its session directory must remain private. Blender's normal file and rendering capabilities remain available to the artist.
