# Architecture decisions

## 001 • One editor service

Use one versioned project document per dedicated Blender scene. GUI operators and the external MCP server call the same command dispatcher. Validate complete candidate state before changing the scene. Store snapshots for bounded show-level undo and redo. Blender owns the viewport, sound decoding, timeline interaction and render pipeline.

## 002 • Native deterministic curves

Sample independent, seeded artistic paths once per changed cue. Store them in a mesh. Geometry Nodes converts the edges to curves, trims each path and sweeps a circular profile along the visible interval. Normalized animation phase is driven by Blender frame and strip timing. This supports backward seeking and distributed frame rendering without a simulation cache.

## 003 • Local companion process

Run the official MCP SDK on stdio outside Blender. Use a private session directory as a local request mailbox, with atomic publication and a per-session capability. The Blender application timer services the mailbox on its main thread. This avoids a listening network port and background Python threads in Blender. The user starts and stops each session from the sidebar. Trust is limited to the signed-in OS user and the configured client.

## 004 • Project boundaries

Create a dedicated scene for the show. Preserve the user's other scenes and objects. Use named project assets in a user-selected exchange directory. All generated renders and saved show files receive unique names. Limit project inputs, timeline lengths, cue counts and command vocabulary. Use JSON for portable edits, and Blender for native scene archives.


## 005 • Compatibility across LTS releases

Declare Blender 4.5 as the minimum and exercise 5.2 as the primary target. Inspect RNA capabilities where the APIs diverge. The compatibility module selects Sequencer time properties, duration versus end-frame arguments, and the Geometry Nodes modifier input representation. Blender 5.2 exposes modifier inputs as typed RNA properties. Blender 4.5 uses modifier ID properties. Compositor creation handles both the legacy scene tree and standalone compositor node groups. [5.2 API changes](https://developer.blender.org/docs/release_notes/5.2/python_api/), [compositor migration](https://developer.blender.org/docs/release_notes/5.0/migration/compositor_migration/)

The portable format has an explicit version and migration from version 1. Unsupported versions fail validation before a scene is created. Tests cover migration, round trips, LTS-specific rendering and backward seeking. New Blender major versions require a new matrix entry and render checks.

## 006 • Audiovisual export

The choreography scene renders its camera and compositor independently of its cue strips. For movie delivery, a temporary Sequencer scene combines the camera scene strip with an explicit soundtrack strip. Blender encodes the composition with its FFmpeg build. The export restores the playhead and releases the delivery scene. A regression test decodes the AAC stream and checks for signal after the requested start offset.

## 007 • Imported animation and Harbor camera

The path sampler accepts procedural families and four bundled XYZ animation clips. A bounded cache holds the decoded tracks. Both sources feed the same cue meshes, Geometry Nodes graph and strip timing. The Harbor preset samples a shared camera function into native camera and lens keyframes. Blender stores the bridge, city and water as editable meshes. The optional Breakwater film renderer consumes the same cue archive, shot function and tracks with a separate light and reflection model. Its Python packages are only needed to reproduce the film pass. See the [Breakwater guide](breakwater.md).

## 008 • Waterfront motion and photography

`simulation.py` uses the original paths as direction guides and evaluates each stroke at 65 evenly spaced times over its cue. The show, stroke and smoke streams are deterministic. A separate seed per stroke keeps a missing spark from changing all the later ones. The native Geometry Nodes graph stores the true position, trims a straight proxy by elapsed time and restores the trajectory. That makes slow turns and fast starts follow the same clock. A cue strip drives the ascent, spill light and local volumes. The compositor handles optical effects independently.

`optics.py` defines scene controls and the Waterfront camera path. `skyline.py` describes the shared architecture. The optional film renderer builds a world-space smoke grid for each requested frame, then samples transmission at each spark's depth. This permits backward seeks without simulation caches. The [Waterfront guide](waterfront.md) covers the rendering differences.
