"""Render the 8.2-second Sky Run release preview with matching stereo effects."""

import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

import imageio_ffmpeg

from examples import render_sky_run as sky, sky_sound


# Zero-based offsets and lengths, in frames.
SHOTS = ((6, 36), (75, 60), (511, 60), (599, 90))


def main():
    renderer = sky.Renderer(sky.sky_run.project())
    fps = renderer.p["fps"]
    sky.out.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=sky.out) as tmp:
        audio = Path(tmp) / "effects.wav"
        video = Path(tmp) / "OpenPyro-Sample.mp4"
        sky_sound.soundtrack(renderer.p, renderer.last, audio)
        filters = [
            f"[1:a]atrim=start={start/fps}:duration={length/fps},asetpts=PTS-STARTPTS,"
            f"afade=t=in:d=0.025,afade=t=out:st={length/fps-0.08}:d=0.08[a{i}]"
            for i, (start, length) in enumerate(SHOTS)
        ]
        inputs = "".join(f"[a{i}]" for i in range(len(SHOTS)))
        filters.append(f"{inputs}concat=n={len(SHOTS)}:v=0:a=1[a]")
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        command = [
            ffmpeg, "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", f"{sky.W}x{sky.H}", "-r", str(fps), "-i", "pipe:0",
            "-i", str(audio), "-filter_complex", ";".join(filters),
            "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-threads", "4",
            "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", "-c:a", "aac", "-b:a", "256k", str(video),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
            for start, length in SHOTS:
                for frame in range(start + 1, start + length + 1):
                    proc.stdin.write(memoryview(renderer.frame(frame)).cast("B"))
        if proc.returncode:
            raise RuntimeError("Sample encoding failed")
        subprocess.run([ffmpeg, "-v", "error", "-xerror", "-i", str(video),
                        "-map", "0:v", "-map", "0:a", "-f", "null", "-"], check=True)
        video.replace(sky.out / video.name)


if __name__ == "__main__":
    main()
