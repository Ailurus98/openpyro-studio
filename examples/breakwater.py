"""Generate the editable 24 fps Breakwater rehearsal with four imported animation clips."""

import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from openpyro import model

FPS = 24
BEAT = 60 / 93
LENGTH = 624
PALETTE = {
    "gold": ("#ffbc62", "#ff7d21"),
    "ice": ("#55dcff", "#1680ff"),
    "pearl": ("#fff2d1", "#ffc48f"),
    "rose": ("#ff416a", "#ff3260"),
    "mint": ("#49ffd9", "#1cbfbb"),
    "blue": ("#879bff", "#7556ff"),
}


def show():
    p = model.project("Breakwater", FPS)
    p.update(camera="Harbor", wind=0.045, smoke=False)
    available = [1] * 16

    def add(beat, kind, x, y, z, size, color, duration=2.4):
        start = max(1, 1 + round((beat * BEAT + 0.015) * FPS))
        length = round(duration * FPS)
        track = next(i for i, busy in enumerate(available) if busy <= start)
        available[track] = start + length
        a, b = PALETTE[color]
        c = model.cue(
            kind,
            start,
            x=x,
            y=y,
            z=z,
            size=size,
            track=track + 1,
            color=a,
            end_color=b,
            seed=90 + len(p["cues"]) * 7,
            duration=length,
            group="Harbor" if beat < 12 else "Passage" if beat < 24 else "Finale",
        )
        p["cues"].append(c)

    def pair(beat, kind, x, y, z, size, color, duration=2.4, delay=0.08):
        for sign in (-1, 1):
            add(
                beat + (delay if sign == 1 else 0),
                kind,
                sign * x,
                y + sign * 1.3,
                z,
                size,
                color,
                duration,
            )

    add(0, "Dahlia", -3, 0, 8, 4.3, "gold", 2.9)
    add(0.5, "Pistil", 4, 3, 6.6, 3.2, "ice", 2.1)
    add(2, "Kamuro", 0, 4, 10, 5.4, "pearl", 3.6)
    pair(4, "Spider", 6.4, -1, 5.6, 2.65, "rose", 1.85)
    add(5, "Pistil", 0, -4, 6.5, 2.7, "gold", 1.8)
    pair(6, "Dahlia", 4.1, 1, 8, 3.65, "ice", 2.5, 0.5)
    add(8, "Kamuro", 0, 0, 8.5, 5.6, "gold", 3.5)
    for k in range(5):
        add(
            9 + k / 2,
            "Spider",
            -7.6 + k * 3.8,
            2,
            5 + 1.1 * (k % 2),
            2.0,
            "pearl",
            1.55,
        )
    add(12, "Pistil", -3, 2, 8, 4.8, "mint", 2.5)
    add(13, "Dahlia", 4, -3.5, 7.4, 3.7, "rose", 2.2)
    add(14, "Spider", -0.4, 4, 10, 4.5, "gold", 2.1)
    pair(16, "Kamuro", 4.7, 0, 8.2, 4.1, "gold", 3.6, 0.4)
    add(17, "Pistil", 0, -4, 6.0, 2.9, "ice", 2.4)
    for k in range(4):
        add(
            18 + k / 2,
            "Dahlia",
            6 - 4 * k,
            5 - 2.4 * k,
            5.4 + 0.85 * k,
            2.3,
            "pearl",
            2.3,
        )
    add(20, "Spider", 2.2, -1.8, 7, 4.4, "blue", 2.15)
    add(21, "Pistil", -3.2, 4, 8.9, 4.5, "rose", 2.7)
    pair(22, "Dahlia", 6.4, 1.6, 5.8, 3.1, "gold", 2.4)
    add(24, "Kamuro", 0, 3, 9.6, 5.6, "gold", 3.6)
    pair(25, "Pistil", 6, -3, 6.6, 2.6, "mint", 2.05)
    for k in range(5):
        add(
            26 + k / 2,
            "Spider",
            -7 + 3.5 * k,
            2.6,
            5.6 + (2 - abs(k - 2)) * 0.9,
            2.5,
            "rose",
            1.9,
        )
    pair(28, "Dahlia", 5, 2, 8.7, 4.1, "pearl", 2.6)
    add(29, "Pistil", 0, -4, 7.7, 3.5, "blue", 2.2)
    pair(30, "Kamuro", 5.5, 2, 8.6, 4.5, "gold", 3.8)
    pair(31, "Spider", 8.4, 6, 6.7, 2.75, "ice", 2.3)
    add(32, "Dahlia", 0, 4, 10.0, 5.25, "pearl", 3.05)
    pair(32.5, "Pistil", 3.2, -2, 6.1, 2.1, "rose", 1.65)
    add(34, "Kamuro", 0, 1.2, 9.2, 5.5, "gold", 4.0)
    finale = p["cues"][-1]
    finale["duration"] = LENGTH - finale["start"] + 1
    return model.validate(p)


if __name__ == "__main__":
    with ZipFile(
        Path(__file__).with_name("Breakwater.opyro"), "w", ZIP_DEFLATED
    ) as out:
        out.writestr("project.json", json.dumps(show(), indent=2))
