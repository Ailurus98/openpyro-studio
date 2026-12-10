# Design and review a show

Install the extension ZIP through Blender Preferences, open the OpenPyro sidebar in the 3D Viewport, and create a show. To try the completed example, choose **Open show** and select `examples/Aurora.opyro`.

## Design an effect

Open **Visual Firework Designer**. Choose **New effect** or **Layered preset**. Click a layer to edit its shape, spread, trail length, fade, start color, end color and delay. Delay is a fraction of the parent cue duration. Drag the preview slider or press Play to see a projected preview of the trajectories. The placed cue uses the native Blender renderer.

For a drawn outline, select an unfilled Blender curve without bevel, choose the Curve shape, and click **Capture curve**. This samples the evaluated outline into radial paths. Use Motion to preserve independently sampled XYZ trajectories. Click **Save to show library**, then **Add at playhead** in the main panel. Saving an existing name updates its placed cues. Each show stores its library, layer values and sampled geometry. To share an effect between shows, export a collection containing a placed cue and import that collection in the other show.

### XYZ motion format

Use UTF-8 JSON in the following format. Each path is one spark's ordered local XYZ positions. Z is up. Coordinates describe design-space shapes relative to the cue origin. The layer spread and cue size scale the paths. The renderer trims the paths using normalized length. There are no per-point time stamps.

```json
{"format":"openpyro.xyz/1","paths":[[[0,0,0],[0.4,0,0.6],[0.9,0,0.7]],[[0,0,0],[-0.4,0,0.6],[-0.9,0,0.7]]]}
```

A clip supports 1–512 paths with 2–512 samples each and at most 32,768 samples overall. Coordinates must be finite and between -10 and 10. A show can contain 64 named effects, eight layers per effect and 100,000 imported points in total.

## Edit music timing

Import a soundtrack and click **Analyze** if you want beat suggestions. In **Music timing**, play or scrub to the desired frame, type a label and choose **Add at playhead**. Selecting a marker or detected beat jumps to it. Scrub again and choose **Move / rename** to refine the time or label. **Remove** deletes the selected event. Select a visual strip and choose **Snap active cue to marker** to move its start. Overlapping cues on the same track are rejected.

Use the Music timing controls for edits. The OpenPyro markers drawn on the Blender timeline are display copies. Soundtrack-bound markers use recording-relative frames and follow strip offsets and trims. The editor and cue sheet hide markers falling outside the audible range.

## Import and compare

In **Rehearsal & show review**, choose a visual timeline JSON file and click **Preview visual timeline**. The preview lists additions with frame, duration and proposed track, and identifies each unknown effect. **Apply recognized cues** appends recognized rows as one undoable edit. The source file is read-only. Preview again if the show changed.

```json
{"format":"openpyro.visual/1","fps":24,"cues":[{"frame":1,"duration":36,"effect":"Peony"},{"frame":25,"duration":24,"effect":"Aurora"}]}
```

Frame 1 represents time zero. Import converts both interval endpoints to the destination FPS and assigns available visual tracks. Use exact built-in or show-library effect names. Entries below four destination frames are extended to four frames.

Choose **Earlier show** and **Later show** to compare two saved archives. Leave Later show empty to compare with the current scene. The HTML report uses persistent cue IDs to distinguish moves, edits, removals and additions, including edits to a referenced custom effect.

## Export for Show Review

Enter a revision label, optionally select an earlier show, and click **Export for Show Review**. The exchange folder receives a ZIP with an MP4, a printable cue sheet and a portable project. A previous revision adds an HTML change summary. The **Later show** field is for standalone comparisons. The export always uses the active show.

The **Audio cleared for this export** checkbox applies to one export. Leave it off for a silent video and an audio-free archive. Visible music markers are retained at their show times. Enable it when the recording is cleared for the intended distribution. The archive then includes the full source recording so reviewers can edit the trims. Custom Blender scenery and camera edits still require a native Blender file, as in v0.3.
