"""Rebuild the editable Midnight Canopy demo."""

import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from openpyro import model


def show():
    project = model.project("Midnight Canopy", 24)
    project.update(quality="Cinema", glow=0.32, smoke_density=1.1, minimum_end=176)
    palette = [
        ("#12ffdf", "#008ecb"),
        ("#ff1670", "#ed005d"),
        ("#8370ff", "#1b41ef"),
        ("#fff9dc", "#ffae56"),
    ]

    def add(kind, start, track, x, y, z, size, colors, duration):
        project["cues"].append(
            model.cue(
                kind,
                start,
                track=track,
                x=x,
                y=y,
                z=z,
                size=size,
                color=colors[0],
                end_color=colors[1],
                duration=duration,
                seed=track * 91 + start,
            )
        )

    add("Gold Fan", 1, 1, 0, 1, 0.2, 13, ("#ffb32e", "#ff5704"), 61)
    for i in range(5):
        add(
            "Flame Burst",
            4 + abs(i - 2) * 2,
            i + 2,
            (i - 2) * 3,
            -2,
            0,
            3,
            ("#ff3404", "#ff960b"),
            22,
        )
    for i in range(3):
        add(
            "Brocade Crown",
            59 + abs(i - 1) * 5,
            i + 2,
            (i - 1) * 6,
            4,
            10,
            4.1,
            palette[3],
            90,
        )
    for i in range(11):
        row = i // 5
        add(
            "Waterfall Shell",
            73 + row * 7 + i % 3 * 3,
            i + 5,
            (i % 5 - 2) * 4.25 + (1.6 if row == 1 else 0) if i < 10 else 0,
            2 - row,
            9.4 - row * 2.15,
            2.25 if i < 10 else 1.6,
            palette[(i * 2 + row) % 3],
            72,
        )
    add("Silver Arches", 83, 1, 0, -1, 0.2, 9.5, palette[3], 68)
    return model.validate(project)


if __name__ == "__main__":
    with ZipFile(
        Path(__file__).with_name("Midnight Canopy.opyro"), "w", ZIP_DEFLATED
    ) as out:
        out.writestr("project.json", json.dumps(show(), indent=2))
