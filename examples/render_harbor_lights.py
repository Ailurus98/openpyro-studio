"""Rebuild the original 57-cue Waterfront choreography at Blender frame precision."""

import argparse
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from openpyro import model, optics

palette = {
    "gold": ("#ffbc50", "#ff6e18"),
    "rose": ("#ff1557", "#ff0154"),
    "ice": ("#03fce1", "#00a6ef"),
    "blue": ("#5384ff", "#7841ff"),
    "pearl": ("#fff1c9", "#ff9c42"),
    "pink": ("#ff4cdb", "#f9197c"),
}

cues = []


def add(t, kind, x, y, z, size, hue, duration):
    a, b = palette[hue]
    start = 1 + round(t * 48)
    span = round(duration * 48)
    track = next(
        i
        for i in range(1, optics.TRACKS + 1)
        if all(
            c["track"] != i
            or c["start"] >= start + span
            or c["start"] + c["duration"] <= start
            for c in cues
        )
    )
    cue = model.cue(
        kind,
        start,
        duration=span,
        x=x,
        y=y,
        z=z,
        size=size,
        color=a,
        end_color=b,
        track=track,
        seed=231 + len(cues),
        group=kind,
    )
    cue["id"] = f"{cue['seed']:032x}"
    cues.append(cue)


for i in range(-2, 3):
    add(
        0.09 + 0.11 * abs(i),
        "Dahlia",
        i * 6,
        1,
        8.4 + 1.3 * (2 - abs(i)),
        3.55,
        ["ice", "rose", "gold", "rose", "ice"][i + 2],
        1.9,
    )
for wave in range(3):
    for i in range(-3, 4):
        hue = (
            ("rose", "blue", "ice"),
            ("ice", "pink", "blue"),
            ("pink", "ice", "rose"),
        )[wave][abs(i) % 3]
        add(
            0.55 + wave * 1.32 + 0.084 * (3 - abs(i)),
            "Pistil" if wave == 1 else "Dahlia",
            4.1 * i,
            -1,
            5.2 + 0.85 * (abs(i) % 2),
            2.18,
            hue,
            1.58,
        )
for i in range(-2, 3):
    add(
        1.14 + 0.16 * (i + 2),
        "Kamuro",
        i * 6.55,
        3,
        10.5 - 0.5 * abs(i),
        4.5,
        "pearl" if i % 2 else "gold",
        2.28,
    )
for i in range(-3, 4):
    add(
        2.17 + 0.13 * abs(i),
        "Spider",
        4.4 * i,
        1,
        8.4 + (i % 2) * 1.4,
        3.65,
        ["blue", "ice", "rose", "pearl"][abs(i)],
        1.86,
    )
for i in range(-2, 3):
    add(
        2.97 + 0.095 * (2 - abs(i)),
        "Kamuro",
        i * 6.75,
        4,
        10.8 - 0.6 * abs(i),
        5.3,
        "gold" if i % 2 else "pearl",
        2.05,
    )
for i in range(-2, 3):
    add(
        3.34 + 0.1 * abs(i),
        "Dahlia",
        i * 5.7,
        0,
        8.3 + 0.55 * (2 - abs(i)),
        3.45,
        ["ice", "rose", "blue", "pink", "ice"][i + 2],
        1.64,
    )

for i in range(-1, 2):
    add(0.64 + 0.09 * abs(i), "Spider", i * 9, 5, 12, 5.4, "pearl", 1.85)
    add(
        2.68 + 0.1 * abs(i),
        "Dahlia",
        i * 10,
        6,
        12.35,
        5.9,
        "rose" if i else "ice",
        2.1,
    )
    add(3.04 + 0.12 * abs(i), "Spider", i * 10, 6, 12.35, 5.8, "pearl", 1.97)


def project():
    p = model.project("Harbor Lights", 48)
    p.update(
        camera="Waterfront",
        quality="Cinema",
        view_mode="Photographic",
        minimum_end=336,
        cues=cues,
        smoke_density=0.84,
        smoke_drift=0.41,
        wind=0.11,
        afterglow=7.8,
        shutter=0.54,
        glow=0.21,
        exposure=-0.2,
        cloud_cover=0.34,
        irregularity=0.91,
    )
    return model.validate(p)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--frame", type=int)
    parser.add_argument("--show", type=Path, help="Use an edited Waterfront archive")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output path")
    p = project()
    if args.show:
        with ZipFile(args.show) as z:
            p = model.validate(json.loads(z.read("project.json")))
    if args.output.suffix == ".opyro":
        with ZipFile(args.output, "x", ZIP_DEFLATED) as z:
            z.writestr("project.json", json.dumps(p, indent=2))
        return
    from examples.film import render

    render(p, args.output, args.frame)


if __name__ == "__main__":
    main()
