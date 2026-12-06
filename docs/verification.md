# Release verification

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

## Performance sample

The benchmark builds 64 cues distributed across the eleven families, measures 30 individual Chrysanthemum path constructions, and seeks through 33 frames with dependency-graph updates. Local CPU was an Intel Core i7-1355U. Blender used six worker threads. Values below are from one run per release and exclude viewport drawing and disk encoding.

| Blender | Median path build | Build 64-cue scene | Median seek | Maximum seek |
| --- | ---: | ---: | ---: | ---: |
| 5.2.5 LTS | 1.92 ms | 0.299 s | 1.97 ms | 2.36 ms |
| 4.5.17 LTS | 2.02 ms | 0.291 s | 2.57 ms | 3.32 ms |

Rendering and animation evaluation use Blender's native engine. These measurements support shipping the Python implementation for this workload. A Rust extension would add OS and CPU architecture builds plus CPython ABI qualification. Audio spectral analysis already uses compiled NumPy operations. Serialization and local transport operate once per command. Reassess those components separately if profiling a representative large show identifies a bottleneck.

## Release limits

- The implemented envelope is 512 cues, 16 visual tracks and 21,600 frames. The measured workload was 64 cues. Sustained playback frame rate depends on the graphics hardware, materials and visible cue density.
- Tempo and section detection use a global pulse estimate and energy changes. Changing-tempo recordings, syncopation and quiet passages can need manual timing. A professional music corpus and reference-footage comparison remain outstanding.
- Rendering and analysis execute synchronously. The editor can remain busy while a long export finishes. MCP render calls wait up to 30 minutes. A timeout can occur after Blender has accepted a job.
- The portable show format carries authored cues, soundtrack, timing, camera preset and environment settings. Use a native Blender file for custom models, advanced mixer settings and manual node edits. Imported community presets use the same validated cue schema.
- The graphical smoke test exercises core workspace operations. Drag-and-drop ergonomics, external asset-library browsing, diverse GPUs, accessibility and sustained operator use still need broader hands-on qualification.
- The local bridge trusts processes running as the signed-in user. Its session directory must remain private. Blender's normal file and rendering capabilities remain available to the artist.
