# OpenPyro Fireworks Studio

[![Harbor Lights, a five-second animated preview of fireworks over the Breakwater skyline](examples/HarborLights.webp)](examples/HarborLights.mp4?raw=true)

[Watch Harbor Lights in Full HD](examples/HarborLights.mp4?raw=true) · 5 seconds · 1920 × 1080 · 48 fps

OpenPyro Fireworks Studio 0.5.0 is a Blender extension for designing, editing and rendering virtual fireworks shows. This preview targets **Blender 5.2 LTS** and also runs on **4.5 LTS**. The editor works offline. A separate local MCP companion lets an agent use the same show commands.

## Nightfall graphics demo

Open the Nightfall stage or harbor project in the examples folder to see the same cues against two environments. The release includes editable Blender scenes and a four-second video rendered with **Export video**. The stage camera cuts overhead at frame 27.

Kamuro has drooping embers, Pistil has independently fading shells, and Spider has sparse broken arms. Adjust spark brightness and trail profile per custom layer. Choose Cinema for drifting smoke that catches later flashes. Use the environment controls for density, drift, bloom, exposure and motion blur.

## Design a custom effect and export a review

Open `examples/Aurora.opyro` for a short rehearsal containing a layered burst, a captured curve, and an imported XYZ clip. Use **Visual Firework Designer** to edit any layer, **Music timing** to refine beats and snap cues, and **Rehearsal & show review** to preview a visual timeline, compare saved shows, or export a revision. The [designer and review guide](docs/show-review.md) includes both import formats and the audio distribution options.

## Open the festival demo

Install the extension ZIP, choose **Open show** in the OpenPyro sidebar, then select `examples/Neon.opyro`. This 6-second, 24 fps rehearsal includes 30 cues and an original electronic loop. Try frame 101 for the full stage. Use **Export video** to render the active camera and soundtrack.

## Breakwater

![Breakwater film pass above a night harbor](examples/Breakwater.jpg)

Open `examples/Breakwater.opyro` for a 26-second, 24 fps show with an illuminated bridge, animated water, a skyline and three moving camera shots. Try frames 118, 220 and 499. The film uses a separate offline renderer for the same 3D motion. The example is silent so you can add your own soundtrack.

## Start with the example

1. In Blender, open **Edit → Preferences → Get Extensions**. In the upper-right menu, choose **Install from Disk** and select `openpyro_studio-0.5.0.zip`.
2. In the 3D Viewport, press **N** and select the **OpenPyro** tab.
3. Choose **Open show** and select `examples/Afterglow.opyro`. The archive includes six cues and an original soundtrack. Blender creates a separate show scene.
4. Choose **Open studio workspace**. Select the OpenPyro tab again if needed. Drag the upper edge of the Sequencer upward for more track space.
5. Scrub to frame **36** or click **Render still** there. Press **Space** to rehearse. **Export video** writes an MP4, and **Open exchange folder** takes you to the output.

## Festival stage

In a show, select **Stage View** in the Camera menu and click **Apply**.
The preset faces an editable concert stage with a raised deck, truss, speakers, LED wall and colored lighting.
Press **Numpad 0** for its camera view. Your cue positions and timing carry over when you change camera presets.
Choose **Front of house**, **Side stage**, or **Overhead** in the Stage View panel. Choose a **Show camera** in this scene and press **Camera** to use it. You can switch while playing the show. Each view has an editable camera.

Select a **Stage collection** and click **Use collection** to replace the starter set. Collections outside the show appear as instances. Existing objects already in the show stay in their original collections. **Starter stage** restores the built-in set. Use a clean collection from another scene when you want to switch sets without overlapping scenery.

Save as a Blender file to preserve edits to scenery and cameras. Use **File → External Data → Pack Resources** to keep the audio with it. Portable `.opyro` archives store the stage preset and choreography, while the Blender file stores custom geometry and camera edits.
**Open show** can load the silent `examples/Festival.opyro` rehearsal with sample fountain and burst cues.

## Design a show

Create a new show from the sidebar. Select an effect thumbnail, set its center, radius, colors, duration and variation, then choose **Add at playhead**. Equal seeds yield equal path shapes. Cues can overlap on different visual tracks. Channel 1 holds the music and channels 2–17 represent visual tracks 1–16.

Use the Sequencer to scrub, snap, zoom, move and trim cues. Select a cue from the sidebar list to load its settings and jump to its start. **Apply to cue** changes those settings. **Duplicate** places a copy immediately after the original. **Apply colors to group** recolors cues sharing the selected cue's group name. Native Sequencer selection supports group moves. Studio undo and redo retain up to 40 in-session show edits per scene.

Import a WAV, FLAC, OGG or MP3 soundtrack. Its strip displays a waveform. **Analyze** estimates tempo and locates transients, beat frames and changes in energy. **Add beat cues** places a suggestion every four detected beats. Undo the suggestion as one edit or refine individual cues manually. Audio-analysis frame numbers are relative to the beginning of the recording. The cue generator accounts for the soundtrack's position in the show.

## Library and presentation

Choose **Flame Burst** for a short pulse or **Flame Column** for a sustained virtual effect. Set the base location, height, width, frame duration, colors and variation. Click **Add at playhead**, or select an existing cue and click **Apply to cue**. Each mesh, material and light evaluates directly from the timeline, including backward seeks.

The other 15 effects are Peony, Chrysanthemum, Willow, Palm, Ring, Crossette, Strobe, Glitter, Fountain, Comet, Crackling, Kamuro, Dahlia, Pistil and Spider. The last four use imported 3D motion from [Todd Gray’s MIT-licensed project](https://github.com/toddegray/fireworks). See the [Breakwater guide](docs/breakwater.md).

- Choose **Save selection** to export selected cue strips as a reusable `.opreset` collection. The Group field supplies the collection name. **Place collection** anchors it at the playhead and track, preserving relative timing and adapting to the current frame rate.
- Drag an `.opreset` from the file manager onto the Sequencer to place it at the pointer. The source bundle contains 17 examples under `examples/library`.
- **Export cue sheet** writes printable HTML in the exchange folder. Open the report in your browser to print or save as PDF. It lists visual track numbers and times relative to frame 1. **Analyze** a soundtrack first to add markers. Trims and offsets apply to the displayed music markers. Silent shows work directly.
- To browse thumbnails in Blender's Asset Browser, add `examples/library` under **Preferences → File Paths → Asset Libraries**. In a show scene, right-click a tagged effect and choose **Place OpenPyro cue at playhead**. The native library contains rendered previews. The context-menu action creates editable procedural cues.
- Choose **Audience**, **Wide**, **Orbit** or **Harbor** and click **Apply**. Set the sky, trail drift and smoke, then apply the environment. **Preview** uses EEVEE in the editor and a low-sample Cycles render in background mode. **Cinema** enables higher-sample Cycles and optional volumetric smoke. Each cue has an animated light.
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
python -m pip install .
python -m unittest discover -s tests -v
blender -b --factory-startup --python-exit-code 1 --python tests/blender_checks.py
blender -b --factory-startup --python-exit-code 1 --python tests/stage_checks.py
blender -b --factory-startup --python-exit-code 1 --python benchmarks/profile.py
blender -b --command extension build --source-dir openpyro --output-dir .
blender -b --command extension validate openpyro_studio-0.5.0.zip
```

Set `BLENDER_EXE` to run the live stdio integration test during unittest discovery. Set `OPENPYRO_PACKAGE` to the built extension ZIP to test installation and activation in a disposable Blender profile. The graphical smoke test is `tests/window_checks.py` and expects a fresh, windowed Blender process. The repository includes a two-LTS CI matrix for Windows, Linux and macOS.

See the [reuse audit](docs/reuse.md), [architecture decisions](docs/architecture.md) and [verification record and release limits](docs/verification.md). The code and original assets are distributed under [GPL-3.0-or-later](LICENSE).
