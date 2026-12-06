# OpenPyro Studio

OpenPyro Studio 0.1.0 is a Blender extension for designing, editing and rendering virtual fireworks shows. This preview targets **Blender 5.2 LTS** and also runs on **4.5 LTS**. The editor works offline. A separate local MCP companion lets an agent use the same show commands.

## Start with the example

1. In Blender, open **Edit → Preferences → Get Extensions**. In the upper-right menu, choose **Install from Disk** and select `openpyro_studio-0.1.0.zip`.
2. In the 3D Viewport, press **N** and select the **OpenPyro** tab.
3. Choose **Open show** and select `examples/Afterglow.opyro`. The archive includes six cues and an original soundtrack. Blender creates a separate show scene.
4. Choose **Open studio workspace**. Select the OpenPyro tab again if needed. Drag the upper edge of the Sequencer upward for more track space.
5. Scrub to frame **36** or click **Render still** there. Press **Space** to rehearse. **Export video** writes an MP4, and **Open exchange folder** takes you to the output.

## Design a show

Create a new show from the sidebar. Select an effect thumbnail, set its center, radius, colors, duration and variation, then choose **Add at playhead**. Equal seeds yield equal path shapes. Cues can overlap on different visual tracks. Channel 1 holds the music and channels 2–17 represent visual tracks 1–16.

Use the Sequencer to scrub, snap, zoom, move and trim cues. Select a cue from the sidebar list to load its settings and jump to its start. **Apply to cue** changes those settings. **Duplicate** places a copy immediately after the original. **Apply colors to group** recolors cues sharing the selected cue's group name. Native Sequencer selection supports group moves. Studio undo and redo retain up to 40 in-session show edits per scene.

Import a WAV, FLAC, OGG or MP3 soundtrack. Its strip displays a waveform. **Analyze** estimates tempo and locates transients, beat frames and changes in energy. **Add beat cues** places a suggestion every four detected beats. Undo the suggestion as one edit or refine individual cues manually. Audio-analysis frame numbers are relative to the beginning of the recording. The cue generator accounts for the soundtrack's position in the show.

## Library and presentation

The library includes Peony, Chrysanthemum, Willow, Palm, Ring, Crossette, Strobe, Glitter, Fountain, Comet and Crackling.

- Choose **Save selection** to export selected cue strips as a reusable `.opreset` collection. The Group field supplies the collection name. **Place collection** anchors it at the playhead and track, preserving relative timing and adapting to the current frame rate.
- Drag an `.opreset` from the file manager onto the Sequencer to place it at the pointer. The source bundle contains 11 examples under `examples/library`.
- To browse thumbnails in Blender's Asset Browser, add `examples/library` under **Preferences → File Paths → Asset Libraries**. In a show scene, right-click a tagged effect and choose **Place OpenPyro cue at playhead**. The native library contains rendered previews. The context-menu action creates editable procedural cues.
- Choose **Audience**, **Wide** or **Orbit** and click **Apply**. Set the sky, trail drift and smoke, then apply the environment. **Preview** uses EEVEE in the editor and a low-sample Cycles render in background mode. **Cinema** enables higher-sample Cycles and optional volumetric smoke. Each cue has an animated light.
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
blender -b --factory-startup --python-exit-code 1 --python benchmarks/profile.py
blender -b --command extension build --source-dir openpyro --output-dir .
blender -b --command extension validate openpyro_studio-0.1.0.zip
```

Set `BLENDER_EXE` to run the live stdio integration test during unittest discovery. Set `OPENPYRO_PACKAGE` to the built extension ZIP to test installation and activation in a disposable Blender profile. The graphical smoke test is `tests/window_checks.py` and expects a fresh, windowed Blender process. The repository includes a two-LTS CI matrix for Windows, Linux and macOS.

See the [reuse audit](docs/reuse.md), [architecture decisions](docs/architecture.md) and [verification record and release limits](docs/verification.md). The code and original assets are distributed under [GPL-3.0-or-later](LICENSE).
