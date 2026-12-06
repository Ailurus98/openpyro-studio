"""Portable project format and validation. All times are inclusive-start frames."""

import math
import re
import uuid
from copy import deepcopy

KINDS = (
    "Peony",
    "Chrysanthemum",
    "Willow",
    "Palm",
    "Ring",
    "Crossette",
    "Strobe",
    "Glitter",
    "Fountain",
    "Comet",
    "Crackling",
)
COLORS = ("#ff9971", "#ffd781", "#7acbff", "#ee8dff", "#a5ffcc")
LIMIT = 512
LAST_FRAME = 21600
CUE_FIELDS = {
    "kind",
    "start",
    "duration",
    "track",
    "x",
    "y",
    "z",
    "size",
    "color",
    "end_color",
    "seed",
    "group",
}


def integer(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} requires an integer from {low} to {high}")
    return value


def number(value, low, high, name):
    if (
        type(value) not in (float, int)
        or not math.isfinite(value)
        or not low <= value <= high
    ):
        raise ValueError(f"{name} must be between {low} and {high}")


def title(value):
    if (
        not isinstance(value, str)
        or not 1 <= len(value.strip()) <= 80
        or not value.isprintable()
    ):
        raise ValueError("Use a printable name of 1 to 80 characters")
    return value


def project(name="Untitled show", fps=24):
    return {
        "version": 2,
        "name": title(name),
        "fps": integer(fps, 12, 60, "fps"),
        "cues": [],
        "environment": "Night",
        "camera": "Audience",
        "quality": "Preview",
        "wind": 0.0,
        "smoke": True,
        "audio_start": 1,
        "audio_in": 0,
        "audio_out": 0,
        "audio": None,
        "analysis": None,
    }


def cue(kind="Peony", start=1, **changes):
    if set(changes) - CUE_FIELDS:
        raise ValueError("Unknown cue property")
    return dict(
        {
            "id": uuid.uuid4().hex,
            "kind": kind,
            "start": start,
            "duration": 56,
            "track": 1,
            "x": 0.0,
            "y": 0.0,
            "z": 6.0,
            "size": 4.0,
            "color": COLORS[0],
            "end_color": COLORS[1],
            "seed": 1,
            "group": "Main",
        },
        **changes,
    )


def validate(p):
    if isinstance(p, dict) and type(p.get("version")) is int and p["version"] == 1:
        p = dict(p, version=2, wind=0.0, smoke=True, audio_start=1)
    if isinstance(p, dict) and p.get("version") == 2:
        p = {"audio_in": 0, "audio_out": 0, **p}
    if (
        not isinstance(p, dict)
        or p.keys() != project().keys()
        or type(p["version"]) is not int
        or p["version"] != 2
    ):
        raise ValueError("Unsupported project format or fields")
    title(p["name"])
    integer(p["fps"], 12, 60, "fps")
    if p["environment"] not in ("Night", "Dusk", "Day") or p["camera"] not in (
        "Audience",
        "Wide",
        "Orbit",
    ):
        raise ValueError("Unknown environment or camera")
    if p["quality"] not in ("Preview", "Cinema"):
        raise ValueError("Unknown quality")
    number(p["wind"], -1, 1, "wind")
    if type(p["smoke"]) is not bool:
        raise ValueError("Smoke must be true or false")
    integer(p["audio_start"], 1, LAST_FRAME, "audio start")
    for key in ("audio_in", "audio_out"):
        integer(p[key], 0, LAST_FRAME, key)
    if p["audio"] is not None:
        if not isinstance(p["audio"], str) or not re.fullmatch(
            r"[\w -]{1,90}\.(wav|mp3|flac|ogg)", p["audio"], re.I
        ):
            raise ValueError("Use a WAV, MP3, FLAC or OGG asset name")
    a = p["analysis"]
    if a is not None:
        if (
            not p["audio"]
            or not isinstance(a, dict)
            or set(a) != {"bpm", "beats", "onsets", "sections"}
        ):
            raise ValueError("Invalid music analysis")
        number(a["bpm"], 0, 400, "bpm")
        for key in ("beats", "onsets", "sections"):
            values = a[key]
            if not isinstance(values, list) or len(values) > LAST_FRAME:
                raise ValueError("Invalid analysis frame list")
            for frame in values:
                integer(frame, 1, LAST_FRAME, key)
            if values != sorted(set(values)):
                raise ValueError("Analysis frames must increase")
    if not isinstance(p["cues"], list) or len(p["cues"]) > LIMIT:
        raise ValueError(f"A project supports up to {LIMIT} cues")
    seen = set()
    tracks = {}
    for c in p["cues"]:
        if not isinstance(c, dict) or set(c) != CUE_FIELDS | {"id"}:
            raise ValueError("Unknown or missing cue properties")
        if (
            not isinstance(c["id"], str)
            or not re.fullmatch("[0-9a-f]{32}", c["id"])
            or c["id"] in seen
        ):
            raise ValueError("Cue IDs must be unique hexadecimal UUIDs")
        seen.add(c["id"])
        if c["kind"] not in KINDS:
            raise ValueError("Unknown visual effect")
        integer(c["start"], 1, LAST_FRAME, "start")
        integer(c["duration"], 4, 1200, "duration")
        end = c["start"] + c["duration"]
        if end > LAST_FRAME + 1:
            raise ValueError("Cue extends beyond the project limit")
        integer(c["track"], 1, 16, "track")
        tracks.setdefault(c["track"], []).append((c["start"], end))
        integer(c["seed"], 0, 2**31 - 1, "seed")
        for key in ("x", "y", "z"):
            number(c[key], -100, 100, key)
        number(c["size"], 0.1, 30, "size")
        for key in ("color", "end_color"):
            if not isinstance(c[key], str) or not re.fullmatch(
                r"#[a-fA-F0-9]{6}", c[key]
            ):
                raise ValueError(f"{key} requires #RRGGBB")
        title(c["group"])
    for spans in tracks.values():
        spans.sort()
        if any(b[0] < a[1] for a, b in zip(spans, spans[1:])):
            raise ValueError(
                "Cues overlap on the same track. Choose another track or time."
            )
    return p


def change(p, ids, updates, duplicate=False):
    if not ids or len(ids) != len(set(ids)) or set(updates) - CUE_FIELDS:
        raise ValueError("Supply unique cue IDs and editable properties")
    selected = [c for c in p["cues"] if c["id"] in ids]
    if len(selected) != len(ids):
        raise ValueError("A selected cue no longer exists")
    for original in selected:
        c = deepcopy(original) if duplicate else original
        if duplicate:
            c["id"] = uuid.uuid4().hex
            c["start"] += c["duration"]
            p["cues"].append(c)
        c.update(updates)
    return validate(p)
