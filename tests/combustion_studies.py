"""Isolate the three reference shells on black, using Sky Run's spark pass."""

import sys
from pathlib import Path

import cv2 as cv
import imageio_ffmpeg
import numpy as np
from numba import set_num_threads

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from examples import film, sky_run
from examples.render_sky_run import Shell
from openpyro import physics


def main():
    set_num_threads(2)
    noise = np.zeros((576, 576), "f")
    p = sky_run.project()
    sky_run.out.mkdir(exist_ok=True)
    writer = imageio_ffmpeg.write_frames(
        str(sky_run.out / "Combustion-Studies.mp4"),
        (1728, 648),
        fps=30,
        macro_block_size=2,
        pix_fmt_in="bgr24",
        codec="libx264",
        quality=9,
    )
    light = np.zeros((1080, 1920, 3), "f")
    clear = np.ones((55, 270, 480), "f")
    axes = np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])
    writer.send(None)
    try:
        for kind, color, end in [
            ("Chrysanthemum", "#ffcc65", "#f9630a"),
            ("Willow", "#ffe496", "#d24509"),
            ("Peony", "#ff2416", "#e70503"),
        ]:
            c = next(c for c in p["cues"] if c["kind"] == kind)
            c.update(start=1, x=0.0, y=0.0, z=0.0, color=color, end_color=end)
            with physics.configure(**p["physics"]):
                shell = Shell(c, p)
            # Lock onto a long-lived, laterally moving head for the macro shot.
            score = shell.samples[:, 8:34, 0].mean(1) * abs(shell.xyz[:, 21, 0])
            path = shell.xyz[score.argmax()]
            wide = (np.array([0.0, -13.0, -0.95]), axes, 2750.0 / shell.size)

            def follow(t, path=path, shell=shell):
                at = 64 * t / shell.duration
                j = int(at)
                target = path[j] + (at - j) * (path[j + 1] - path[j])
                return (target - (0.0, 1.6, 0.0), axes, 1220.0)

            frame = np.zeros((648, 1728, 3), np.uint8)
            for i, label in enumerate(
                [kind + "   /   1x", "Break   /   0.25x", "Tracking   /   0.25x"]
            ):
                cv.putText(
                    frame,
                    label,
                    (576 * i + 24, 622),
                    cv.FONT_HERSHEY_SIMPLEX,
                    0.72,
                    (175, 193, 213),
                    1,
                    cv.LINE_AA,
                )
            for n in range(c["duration"] - 1):
                for col in range(3):
                    dt = (1 if col == 0 else 0.25) / 30
                    t = n * dt + (0.14 * shell.duration if col == 2 else 0.0)
                    shutter = dt * p["shutter"]
                    cam, prev = (
                        (follow(t), follow(t - shutter)) if col == 2 else (wide, wide)
                    )
                    light.fill(0)
                    shell.draw(light, cam, prev, t, shutter, clear)
                    roi = cv.GaussianBlur(light[252:828, 672:1248], (5, 5), 0.63)
                    roi += film.bloom(roi, p["glow"], p)
                    frame[:576, col * 576 : (col + 1) * 576] = film.develop(
                        roi,
                        2 ** p["exposure"],
                        p["latitude"],
                        p["highlight_color"],
                        0,
                        noise,
                    )
                writer.send(frame.tobytes())
            print(kind, len(shell.fragments.release), flush=True)
    finally:
        writer.close()


if __name__ == "__main__":
    main()
