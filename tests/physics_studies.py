"""Isolated review reels, using the production Sky Run renderer unchanged."""

import sys
from pathlib import Path
from unittest.mock import patch

import cv2
import imageio_ffmpeg
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from examples import render_sky_run as film
from examples import sky_run

CASES = [
    ("Flame Burst",),
    ("Flame Column",),
    ("Chrysanthemum",),
    ("Willow",),
    ("Peony",),
    ("Ring",),
    ("Butterfly",),
    ("Crossette",),
    ("Peony", "Crackle Cloud", "Chrysanthemum"),
    ("Brocade Rain", "Nishiki Kamuro", "Kamuro"),
    ("Silver Cascade",),
    ("Willow",),
]


def study(index):
    show = sky_run.project()
    catalog = {c["kind"]: c for c in show["cues"]}
    show["cues"] = []
    show["wind"] = 1.0 if index == 10 else 0.26
    if index == 11:
        show["physics"] = {"tail": 2, "residual": 2}
    camera = sky_run.camera(0, show)
    for j, kind in enumerate(CASES[index]):
        c = catalog[kind].copy()
        start = 1 + 9 * j
        c.update(
            start=start,
            x=1.8 + j * 0.64,
            y=-46.0,
            z=0.0 if index < 2 else 3.7,
            size=4.6 if index < 2 else 3.25,
            duration=39 if index < 2 else 91,
        )
        show["cues"].append(c)
    return film.Renderer(show), camera


def main():
    out = sky_run.out
    writer = imageio_ffmpeg.write_frames(
        str(out / "Physics-Closeups.mp4"),
        (960, 540),
        fps=15,
        macro_block_size=2,
        pix_fmt_in="bgr24",
        codec="libx264",
        quality=8,
    )
    writer.send(None)
    try:
        for i, case in enumerate(CASES):
            renderer, pose = study(i)
            frames = []
            with patch.object(sky_run, "camera", return_value=pose):
                stop = 133 if i == 11 else 109 if i in (1, 8, 9, 10) else 91
                for n in range(1, stop, 2):
                    frame = renderer.frame(n)
                    writer.send(
                        cv2.resize(
                            frame, (960, 540), interpolation=cv2.INTER_AREA
                        ).tobytes()
                    )
                    if n in (3, 13, 23, 33, 45, 63, 81, 99, 115, 129):
                        frames.append(
                            cv2.resize(frame, (240, 135), interpolation=cv2.INTER_AREA)
                        )
            cv2.imwrite(str(out / f"validation-{i}.jpg"), np.hstack(frames))
            print(i, case, flush=True)
    finally:
        writer.close()


if __name__ == "__main__":
    main()
