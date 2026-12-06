"""An original five-second pulse and bell motif, synthesized for the demo."""

from array import array
from math import exp, pi, sin
import sys
import wave


def write_score(path):
    rate = 22050
    frames = array("h")
    notes = (220, 329.63, 440, 392, 261.63, 392, 523.25, 440)
    for i in range(round(rate * 128 / 24)):
        t = i / rate
        eighth = int(t * 4)
        beat = t % 0.5
        note = t % 0.25
        pitch = notes[eighth % len(notes)]
        bell = (sin(2 * pi * pitch * t) + 0.25 * sin(4 * pi * pitch * t)) * exp(
            -12 * note
        )
        pulse = sin(2 * pi * (55 * beat + 1.7 * (1 - exp(-20 * beat)))) * exp(
            -22 * beat
        )
        fade = min(1, t * 80, (128 / 24 - t) * 4)
        frames.append(round(12000 * (0.43 * bell + 0.57 * pulse) * fade))
    if sys.byteorder != "little":
        frames.byteswap()
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", ""))
        out.writeframes(frames.tobytes())
