# OpenPyro | 3D Fireworks Simulator & Show Designer for Blender

**[Download the Blender extension](https://github.com/Ailurus98/openpyro-studio/releases/download/v8.1.0/openpyro_studio-8.1.0.zip)** · [Watch Sky Run with sound](https://raw.githubusercontent.com/Ailurus98/openpyro-studio/main/examples/Sky-Run-preview.mp4) · [Get the editable Harbor Lights show](https://github.com/Ailurus98/openpyro-studio/releases/download/v0.7.5/Harbor-Lights.opyro)

OpenPyro is a free, open-source fireworks animation app that runs inside **Blender 4.5 or 5.2 LTS**. Choose from 51 effects, sync bursts to music and export a 3D fireworks show as an MP4. The Blender add-on runs offline.

[![Sky Run, a first-person flight through flame jets, aerial shells and falling golden embers](examples/Sky-Run-preview.webp)](https://raw.githubusercontent.com/Ailurus98/openpyro-studio/main/examples/Sky-Run-preview.mp4)

**[Sky Run • 23 seconds • 720p with stereo sound](https://raw.githubusercontent.com/Ailurus98/openpyro-studio/main/examples/Sky-Run-preview.mp4)** shows the earlier flight through all 51 effects. The new editable Combustion flight uses 50 effects. [See how the flight was rendered](docs/sky-run.md).

For a waterfront show with 57 editable cues, [watch Harbor Lights](https://github.com/Ailurus98/openpyro-studio/releases/download/v0.7.5/OpenPyro-Fireworks-Trailer.mp4) or [open it in Blender](https://github.com/Ailurus98/openpyro-studio/releases/download/v0.7.5/Harbor-Lights.blend).

## Studio sidebar in 8.1.0

The sidebar has four tabs. A narrow sidebar shows the same choices in the **Studio** menu.

| Tab | Controls |
| --- | --- |
| Cues | Search by effect or group, page through results, select a cue to load its settings, then choose **Apply to cue**. **Add at playhead** creates a separate cue. |
| Scene | Choose the camera, switch between Designer and Photographic, and adjust smoke, lighting and lens settings. |
| Output | Set render quality, preview a still, export video or open the exchange folder. |
| Show | Open and save shows, import a soundtrack, analyze beats or connect MCP. |

## Make your first fireworks show

1. Download [openpyro_studio-8.1.0.zip](https://github.com/Ailurus98/openpyro-studio/releases/download/v8.1.0/openpyro_studio-8.1.0.zip) and leave it zipped.
2. In Blender, go to **Edit → Preferences → Get Extensions**. Open the top-right menu, choose **Install from Disk** and select the ZIP.
3. In the 3D Viewport press **N**, open **OpenPyro** and choose **Open show**. Select [Harbor-Lights.opyro](https://github.com/Ailurus98/openpyro-studio/releases/download/v0.7.5/Harbor-Lights.opyro).
4. Jump to **frame 181**. Pick a cue, change its colors and click **Apply to cue**. Scrub to **207** to watch the embers fall.
5. Choose **Render still** or **Export video**. **Open exchange folder** takes you to the result.

Want to start with music? Download [Neon](https://github.com/Ailurus98/openpyro-studio/releases/download/v0.7.5/Neon.opyro) and open it the same way. It includes a six-second electronic loop. The [optional MCP companion](#connect-an-mcp-client) is only for controlling the editor from another app.

## What you can create

| Project | Try this |
| --- | --- |
| [Sky Run](docs/sky-run.md) | Fly through all 51 effects with volumetric flame jets, drifting smoke and stereo sound. |
| [Harbor Lights](examples/Harbor%20Lights.opyro) | Change the wind and compare the flight of thin and heavy sparks over water. |
| [Ember Atlas](examples/Ember%20Atlas.opyro) | Scrub through 30 effects, including Saturn, Pixel Heart and Brocade Crown. |
| [Midnight Canopy](examples/Midnight%20Canopy.opyro) | Stage a concert finale with fans, arches and virtual flame columns. |
| [Aurora](examples/Aurora.opyro) | Build a custom firework from layers, a curve or a 3D motion clip. |

## What's new in v8.1.0

[Watch the 8.2-second preview](https://github.com/Ailurus98/openpyro-studio/releases/download/v8.1.0/OpenPyro-Sample.mp4). Rust now handles secondary ember motion and star brightness alongside the primary trajectory solver. The Blender add-on builds trail meshes in batches. The standalone film renderer reuses image buffers and skips empty smoke cells. NumPy remains the fallback on hosts without a compatible library.

For source builds, run `python scripts/build_transport.py` with Rust 1.87 or later before starting Blender or building the ZIP. Set `OPENPYRO_TRANSPORT=numpy` before launch to use the reference solver. Run `python benchmarks/transport_compare.py` to compare four warmed builds per backend with the optional film dependencies installed.

[Simulation settings](docs/physics.md) · [Rendering guide](docs/sky-run.md) · [Release notes and downloads](https://github.com/Ailurus98/openpyro-studio/releases/tag/v8.1.0)

If OpenPyro helps you make a show, **star this repository** or [share your render and settings](https://github.com/Ailurus98/openpyro-studio/issues/new?title=Showcase%3A%20).

<details>
<summary>Explore more sample shows and rendering guides</summary>

## Gradual smoke in 0.7.3

In [Silver Drift](examples/Silver%20Drift.opyro), step from frame **14** to **52**. The flash lights the ascent trail, then the new cloud thickens as it spreads downwind. By frame **165**, later flashes light smoke from earlier bursts. The timing uses seconds and follows strip moves.

Use **Cinema** with **Cinema smoke** enabled. Reopen an .opyro show to generate the new smoke. Older .blend files keep their saved drivers. The [smoke guide](docs/smoke.md) explains how to update a copy.

## Detached embers in 0.7.2

[![Original and updated Harbor Flight at frame 146, cropped at full resolution](examples/Flight-Comparison.jpg)](docs/spark-transport.md)

The flight on the right uses the same camera and 57 cues as the original on the left. Gold arcs shed individual sparks that drift, cool and disappear at different times. The new film pass also changes the shutter, smoke lighting, exposure and glow.

Open [Silver Drift](examples/Silver%20Drift.opyro) for a slower six-second view. Pause at frame **165**, then scrub to **288** to see the smoke after the last sparks have gone out. In **Photographic**, adjust **Detached embers** and choose **Apply atmosphere and lens**. The [guide and research notes](docs/spark-transport.md) cover the eight supported families, the reference footage and both rendering paths.

## Ember Atlas

Open [Ember Atlas](examples/Ember%20Atlas.opyro) in OpenPyro 0.7 for a 48 fps tour of the 30 new presets. Each two-second section compares three effects. The nine-cue finale begins at frame 961. Try frame 45 for cascading embers, 335 for Saturn and its neighboring rings, 845 for a heart and star, and 1045 for the finale.

Select a new cue in the sidebar. **Gravity** scales the downward bend, **Air drag** changes how rapidly a trail approaches its full radius, and **Ember lifetime** changes the fade within the strip. All three default to 1. Choose **Apply to cue** after editing. Motion is procedural and uses normalized artistic units. Scrubbing requires no bake. For a ghost effect, scrub past its dark interval to see it reappear.

The silent trailer uses the animated meshes and smoke transforms sampled by Blender. Its CPU film pass adds labels, glow and projected smoke. Use Blender's native render for your own materials and lighting. To rebuild the trailer on Windows, run `blender -b --factory-startup -P examples/ember_atlas.py` and then `python examples/render_atlas.py` with NumPy, OpenCV, Numba, Pillow and FFmpeg installed. The first command regenerates the example and its thumbnails. The second writes `dist/Ember-Atlas.mp4`.

## Midnight Canopy

Open `examples/Midnight Canopy.opyro` in the updated extension. At 24 fps, frame 17 shows a nine-way Gold Fan with five stage flames. Try frame 39 for the drifting trails and frame 104 for Silver Arches beneath a layered Waterfall Shell and Brocade Crown finale. The 21 cues are individually editable. Rebuild the archive with `python examples/canopy.py`.

For your own show, place fans and arches near ground level and shells above them. The start position is the base of a fan or the center of a shell. Use Cinema with smoke enabled to render the volumes. Wind bends the spark paths, while smoke drift moves the deposited trails. Preview skips the volumes. Flames use animated meshes and rising procedural turbulence so you can scrub without a simulation bake.

## Nightfall graphics demo

Open the Nightfall stage or harbor project in the examples folder to see the same cues against two environments. The [v0.5.0 release](https://github.com/Ailurus98/openpyro-studio/releases/tag/v0.5.0) includes editable Blender scenes and a four-second video rendered with **Export video**. The stage camera cuts overhead at frame 27.

Kamuro has drooping embers, Pistil has independently fading shells, and Spider has sparse broken arms. Adjust spark brightness and trail profile per custom layer. Choose Cinema for drifting smoke that catches later flashes. Use the environment controls for density, drift, bloom, exposure and motion blur.

## Design a custom effect and export a review

Open `examples/Aurora.opyro` for a short rehearsal containing a layered burst, a captured curve, and an imported XYZ clip. Use **Visual Firework Designer** to edit any layer, **Music timing** to refine beats and snap cues, and **Rehearsal & show review** to preview a visual timeline, compare saved shows, or export a revision. The [designer and review guide](docs/show-review.md) includes both import formats and the audio distribution options.

## Open the festival demo

Install the extension ZIP, choose **Open show** in the OpenPyro sidebar, then select `examples/Neon.opyro`. This 6-second, 24 fps rehearsal includes 30 cues and an original electronic loop. Try frame 101 for the full stage. Use **Export video** to render the active camera and soundtrack.

## Breakwater

![Breakwater film pass above a night harbor](examples/Breakwater.jpg)

Open `examples/Breakwater.opyro` for a 26-second, 24 fps show with an illuminated bridge, animated water, a skyline and three moving camera shots. Try frames 118, 220 and 499. The film uses a separate offline renderer for the same 3D motion. The example is silent so you can add your own soundtrack.

</details>

## Festival stage

In a show, select **Stage View** in the Camera menu and click **Apply**.
The preset faces an editable concert stage with a raised deck, truss, speakers, LED wall and colored lighting.
Press **Numpad 0** for its camera view. Your cue positions and timing carry over when you change camera presets.
Choose **Front of house**, **Side stage**, or **Overhead** in the Stage View panel. Choose a **Show camera** in this scene and press **Camera** to use it. You can switch while playing the show. Each view has an editable camera.

Select a **Stage collection** and click **Use collection** to replace the starter set. Collections outside the show appear as instances. Existing objects already in the show stay in their original collections. **Starter stage** restores the built-in set. Use a clean collection from another scene when you want to switch sets without overlapping scenery.

Save as a Blender file to preserve edits to scenery and cameras. Use **File → External Data → Pack Resources** to keep the audio with it. Portable `.opyro` archives store the stage preset and choreography, while the Blender file stores custom geometry and camera edits.
**Open show** can load the silent `examples/Festival.opyro` rehearsal with sample fountain and burst cues.

## Design a show

Create a new show from the sidebar. Select an effect thumbnail, set its center, radius, colors, duration and variation, then choose **Add at playhead**. Equal seeds yield equal path shapes. Cues can overlap on different visual tracks. Channel 1 holds the music and channels 2–49 represent visual tracks 1–48.

Use the Sequencer to scrub, snap, zoom, move and trim cues. Select a cue from the sidebar list to load its settings and jump to its start. **Apply to cue** changes those settings. **Duplicate** places a copy immediately after the original. **Apply colors to group** recolors cues sharing the selected cue's group name. Native Sequencer selection supports group moves. Studio undo and redo retain up to 40 in-session show edits per scene.

Import a WAV, FLAC, OGG or MP3 soundtrack. Its strip displays a waveform. **Analyze** estimates tempo and locates transients, beat frames and changes in energy. **Add beat cues** places a suggestion every four detected beats. Undo the suggestion as one edit or refine individual cues manually. Audio-analysis frame numbers are relative to the beginning of the recording. The cue generator accounts for the soundtrack's position in the show.

## Library and presentation

Choose **Flame Burst** for a short pulse or **Flame Column** for a sustained virtual effect. Set the base location, height, width, frame duration, colors and variation. Click **Add at playhead**, or select an existing cue and click **Apply to cue**. Each mesh, material and light evaluates directly from the timeline, including backward seeks.

The original aerial and ground presets include Peony, Chrysanthemum, Willow, Palm, Ring, Crossette, Strobe, Glitter, Fountain, Comet, Crackling, Kamuro, Dahlia, Pistil and Spider. The last four use imported 3D motion from [Todd Gray’s MIT-licensed project](https://github.com/toddegray/fireworks). See the [Breakwater guide](docs/breakwater.md).

- Choose **Save selection** to export selected cue strips as a reusable `.opreset` collection. The Group field supplies the collection name. **Place collection** anchors it at the playhead and track, preserving relative timing and adapting to the current frame rate.
- Drag an `.opreset` from the file manager onto the Sequencer to place it at the pointer. The source bundle contains 51 examples under `examples/library`.
- **Export cue sheet** writes printable HTML in the exchange folder. Open the report in your browser to print or save as PDF. It lists visual track numbers and times relative to frame 1. **Analyze** a soundtrack first to add markers. Trims and offsets apply to the displayed music markers. Silent shows work directly.
- To browse thumbnails in Blender's Asset Browser, add `examples/library` under **Preferences → File Paths → Asset Libraries**. In a show scene, right-click a tagged effect and choose **Place OpenPyro cue at playhead**. The native library contains rendered previews. The context-menu action creates editable procedural cues.
- Choose **Audience**, **Wide**, **Orbit**, **Harbor** or **Waterfront** and click **Apply**. Set the sky, trail drift and smoke, then apply the environment. **Preview** uses EEVEE in the editor and a low-sample Cycles render in background mode. **Cinema** enables higher-sample Cycles and optional volumetric smoke. Each cue has an animated light.
- **Present in camera view** opens a full-screen rendered viewport. Blender's Toggle Window Fullscreen Area command returns to editing. **Export storyboard** generates an HTML contact sheet and up to 24 representative PNGs.
- **Save archive** writes a portable `.opyro` file containing versioned JSON and the soundtrack. Blender's native Save As also preserves hand-edited scenery and cameras. Use **File → External Data → Pack Resources** for a portable native file.

## Connect an MCP client

Install the companion in a separate Python 3.11+ environment. From the source directory run the following commands.

```sh
python -m venv .venv
# Activate the environment using your shell, then run
python -m pip install .
```

The release also includes an installable companion wheel. In Blender, click **Connect MCP** to copy the session directory. Configure your MCP client to launch the installed executable over stdio. Replace the two example paths with the absolute executable and current session directory.

```json
{
  "mcpServers": {
    "openpyro": {
      "command": "/absolute/path/to/.venv/bin/openpyro-mcp",
      "env": { "OPENPYRO_SESSION": "/absolute/path/copied/from/Blender" }
    }
  }
}
```

On Windows the command ends in `.venv\\Scripts\\openpyro-mcp.exe`. The session path changes on reconnection. The temporary directory contains a same-user session capability. Keep it private. Disconnecting or opening a different Blender file closes the session. **Open exchange folder** shows where to place files named by MCP tools. Set `OPENPYRO_EXCHANGE` in Blender's launch environment to choose another folder.

For a first rehearsal, call `create_project`, then `add_visual_effect` with `{"kind":"Ring","start":12,"track":2}`. Read the returned cue ID and call `modify_visual_effect` with that ID and `{"changes":{"color":"#82d6ff","duration":64}}`. Call `render_preview` at frame 36, then `save_project`. The server publishes input and output schemas, eight resources and three workflow prompts. Deletions, history traversal and soundtrack replacement require approval in the Blender sidebar for the specific pending request.

## Develop and verify

The extension is in `openpyro/`, the protocol companion in `mcp_server/`, and source examples in `examples/`. The extension uses Blender's bundled Python and NumPy. The MCP SDK runs in the external environment.

```sh
python -m pip install . numpy
python -m unittest discover -s tests -v
blender -b --factory-startup --python-exit-code 1 --python tests/blender_checks.py
blender -b --factory-startup --python-exit-code 1 --python tests/stage_checks.py
blender -b --factory-startup --python-exit-code 1 --python tests/graphics_checks.py
blender -b --factory-startup --python-exit-code 1 --python tests/waterfront_checks.py
blender -b --factory-startup --python-exit-code 1 --python benchmarks/profile.py
blender -b --command extension build --source-dir openpyro --output-dir .
blender -b --command extension validate openpyro_studio-8.1.0.zip
```

Set `BLENDER_EXE` to run the live stdio integration test during unittest discovery. Set `OPENPYRO_PACKAGE` to the built extension ZIP to test installation and activation in a disposable Blender profile. The graphical smoke test is `tests/window_checks.py` and expects a fresh, windowed Blender process. The repository includes a two-LTS CI matrix for Windows, Linux and macOS.

See the [reuse audit](docs/reuse.md), [architecture decisions](docs/architecture.md) and [verification record and release limits](docs/verification.md). The code and original assets are distributed under [GPL-3.0-or-later](LICENSE).
