# Breakwater

Open the show in OpenPyro Studio 0.2.0 using **Open show** and select `examples/Breakwater.opyro`. It has 47 editable cues on a 24 fps timeline. Press Numpad 0 for the camera view. Scrub to frame 118 for the wide shot, 220 for the elevated pass and 499 for the finale. Use F12 to see the materials and reflections. The show archive contains no soundtrack.

**Harbor** creates three Blender meshes for the skyline, suspension bridge and water surface. It animates the camera and lens for 26 seconds with cuts at frames 187 and 373 at 24 fps. The last pose holds for longer shows. Changing the camera preset hides the harbor set. Switching back reuses the existing geometry. Use a native Blender file to preserve edits to the set.

## Imported motion

This example uses Kamuro, Dahlia, Pistil and Spider. The animation data is adapted from [Todd Gray’s fireworks project at revision 665712e](https://github.com/toddegray/fireworks/tree/665712e65d932fcd1e3f98878cada7e7ec0f9a14). The four shape generators provided the initial particle distributions. We sampled their motion offline, remapped axes to Z-up and normalized the resulting tracks for reuse. The [MIT license and copyright notice](../openpyro/motion/LICENSE) accompany the data. Keep this notice with copies of the clips.

Each gzip file contains consecutive paths. A path has 33 evenly spaced samples, each stored as three signed little-endian 16-bit integers. Divide each coordinate by 15,000 to get its local design-space value. The four clips contain 1,000 paths in total. OpenPyro rotates the tracks using the cue seed and places them in the scene. No remote script runs in Blender.

## Film pass

The optional renderer in `examples/render_breakwater.py` reads the archived choreography and shares the motion loader and shot positions with the Blender extension. It projects the XYZ tracks to a moving camera and adds per-particle decay, glow, smoke, reflections and approaching streaks. Its harbor is generated separately. Blender uses native Geometry Nodes, emissive materials and a water shader, so a Blender render will look different. The script targets this particular 24 fps show and these four motion families.

Use a separate Python environment with NumPy, Numba and OpenCV. Install FFmpeg with libx264 on your PATH to encode a silent movie. Run these commands from the source root.

```sh
python -m pip install numpy numba opencv-python
python examples/render_breakwater.py still.png --frame 221
python examples/render_breakwater.py Breakwater-silent.mp4
```

To regenerate the archive, run `python examples/breakwater.py`. This replaces the sample archive. Save edited copies separately first.

## Music credit for the local test cut

Song: Extra Terra & N3b - Silence (Instrumental) [NCS Release]  
Music provided by NoCopyrightSounds.  
Free Download/Stream: https://ncs.io/en_silence

The local film uses a 26-second excerpt beginning at 02:42.610. The track is separate from the open-source software and its license. Check the [NCS usage terms](https://ncs.io/usage-policy/terms) before publishing a scored version.
