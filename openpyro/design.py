"""Portable visual layers. Only sampled coordinates are stored for imported geometry."""

import math
import re
from random import Random
from . import model
from .paths import strokes

SHAPES = ("Sphere", "Ring", "Fan", "Glitter", "Curve", "Motion")
MAX_DOC = 16 * 1024 * 1024


def layer(shape="Sphere", **values):
    return dict(
        {
            "shape": shape,
            "brightness": 1.0,
            "profile": "Smooth",
            "spread": 1.0,
            "tail": 0.22,
            "fade": 0.38,
            "delay": 0.0,
            "color": "#ff9841",
            "end_color": "#ffdf92",
            "paths": [],
        },
        **values,
    )


def validate_paths(paths):
    if not isinstance(paths, list) or not 1 <= len(paths) <= 512:
        raise ValueError("A motion clip needs 1–512 paths")
    count = 0
    for path in paths:
        if not isinstance(path, list) or not 2 <= len(path) <= 512:
            raise ValueError("Each path needs 2–512 samples")
        count += len(path)
        if count > 32768:
            raise ValueError("Clip exceeds 32,768 points")
        for xyz in path:
            if not isinstance(xyz, list) or len(xyz) != 3:
                raise ValueError("Expected [x, y, z] samples")
            for value in xyz:
                model.number(value, -10, 10, "XYZ coordinate")
        if all(v == path[0] for v in path):
            raise ValueError("Motion path has no length")
    return count


def validate_library(effects):
    if not isinstance(effects, dict) or len(effects) > 64:
        raise ValueError("Use up to 64 custom effects")
    count = 0
    for name, layers in effects.items():
        model.title(name)
        if name in model.KINDS or len(name.encode()) > 55 or name != name.strip():
            raise ValueError("Use a distinct effect name up to 55 UTF-8 bytes")
        if not isinstance(layers, list) or not 1 <= len(layers) <= 8:
            raise ValueError("An effect needs 1–8 layers")
        for entry in layers:
            if (
                not isinstance(entry, dict)
                or (entry.keys() | {"brightness", "profile"}) != layer().keys()
                or entry["shape"] not in SHAPES
            ):
                raise ValueError("Invalid visual layer")
            model.number(entry.get("brightness", 1), 0.1, 4, "brightness")
            if entry.get("profile", "Smooth") not in ("Smooth", "Drooping", "Broken"):
                raise ValueError("Invalid trail profile")
            for key, low, high in (
                ("spread", 0.05, 3),
                ("tail", 0.01, 0.95),
                ("fade", 0.01, 1),
                ("delay", 0, 0.9),
            ):
                model.number(entry[key], low, high, key)
            for key in ("color", "end_color"):
                if not isinstance(entry[key], str) or not re.fullmatch(
                    "#[a-fA-F0-9]{6}", entry[key]
                ):
                    raise ValueError("Use #RRGGBB layer colors")
            if entry["shape"] in ("Motion", "Curve"):
                count += validate_paths(entry["paths"])
            elif entry["paths"] != []:
                raise ValueError("Unexpected geometry")
    if count > 100000:
        raise ValueError("This library exceeds 100,000 imported points")


def motion(doc):
    if (
        not isinstance(doc, dict)
        or set(doc) != {"format", "paths"}
        or doc["format"] != "openpyro.xyz/1"
    ):
        raise ValueError("Expected an openpyro.xyz/1 document")
    validate_paths(doc["paths"])
    return doc["paths"]


def paths(entry, seed):
    for path in base_paths(entry, seed):
        if entry.get("profile") == "Drooping":
            yield [
                (x, y, z - 0.9 * (j / (len(path) - 1)) ** 2)
                for j, (x, y, z) in enumerate(path)
            ]
        else:
            yield path


def base_paths(entry, seed):
    shape = entry["shape"]
    if shape in ("Curve", "Motion"):
        yield from entry["paths"]
    elif shape == "Fan":
        rng = Random(seed)
        for i in range(81):
            angle = (i / 80 - 0.5) * 2.45
            depth = rng.uniform(-0.13, 0.13)
            reach = rng.uniform(0.84, 1.05)
            yield [
                (
                    math.sin(angle) * t * reach,
                    depth * t,
                    math.cos(angle) * t * reach - 0.16 * t * t,
                )
                for t in (j / 18 for j in range(19))
            ]
    else:
        yield from strokes("Peony" if shape == "Sphere" else shape, seed)


def marker_rows(p, end):
    """Return the visible music events with reversible source-frame references."""
    rows = []

    def add(source, label, key):
        frame = source + p["audio_start"] - 1 - p["audio_in"] if p["audio"] else source
        if not p["audio"] or p["audio_start"] <= frame < end:
            rows.append((frame, label, key))

    for key, label in (("sections", "Section"), ("beats", "Beat"), ("onsets", "Onset")):
        for i, source in enumerate((p["analysis"] or {}).get(key, []), 1):
            add(source, f"{label} {i}", f"{key}/{source}")
    for m in p["markers"]:
        add(m["source"], m["name"], m["id"])
    return sorted(rows, key=lambda row: row[0])


def edit_marker(p, args, end):
    import uuid

    key = args.get("key", "")
    beat = False
    if key:
        if "/" in key:
            field, value = key.split("/")
            if field != "beats" or not p["analysis"]:
                raise ValueError("Select a detected beat")
            p["analysis"]["beats"].remove(int(value))
            beat = True
        else:
            old = next((m for m in p["markers"] if m["id"] == key), None)
            if not old:
                raise ValueError("Select a marker")
            beat = old["beat"]
            p["markers"].remove(old)
        if args.get("remove"):
            return
    frame = model.integer(args["frame"], 1, model.LAST_FRAME, "marker frame")
    if p["audio"] and not p["audio_start"] <= frame < end:
        raise ValueError("Place markers inside the visible soundtrack")
    source = frame - p["audio_start"] + 1 + p["audio_in"] if p["audio"] else frame
    p["markers"].append(
        dict(
            id=key if key and "/" not in key else uuid.uuid4().hex,
            source=source,
            name=model.title(args["name"]),
            beat=beat,
        )
    )


def timeline_preview(p, doc):
    if (
        not isinstance(doc, dict)
        or set(doc) != {"format", "fps", "cues"}
        or doc["format"] != "openpyro.visual/1"
    ):
        raise ValueError("Expected an openpyro.visual/1 timeline")
    fps = model.integer(doc["fps"], 12, 60, "source fps")
    if not isinstance(doc["cues"], list) or not 1 <= len(doc["cues"]) <= model.LIMIT:
        raise ValueError("Expected 1–512 visual cues")
    proposed = []
    unknown = []
    for item in doc["cues"]:
        if not isinstance(item, dict) or set(item) != {"frame", "duration", "effect"}:
            raise ValueError("Expected frame, duration and effect")
        name = model.title(item["effect"])
        origin = model.integer(item["frame"], 1, model.LAST_FRAME, "frame") - 1
        span = model.integer(item["duration"], 1, model.LAST_FRAME, "duration")
        start = 1 + round(origin * p["fps"] / fps)
        duration = max(4, 1 + round((origin + span) * p["fps"] / fps) - start)
        if name not in model.KINDS and name not in p["effects"]:
            unknown.append([start, name])
            continue
        track = next(
            (
                n
                for n in range(1, model.optics.TRACKS + 1)
                if all(
                    c["track"] != n
                    or c["start"] >= start + duration
                    or c["start"] + c["duration"] <= start
                    for c in p["cues"] + proposed
                )
            ),
            None,
        )
        if not track:
            raise ValueError(f"No free visual track at frame {start}")
        proposed.append(
            model.cue(name, start, duration=duration, track=track, group="Rehearsal")
        )
    model.validate(dict(p, cues=p["cues"] + proposed))
    return {"cues": proposed, "unknown": unknown}
