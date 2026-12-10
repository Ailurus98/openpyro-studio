"""Typed MCP outputs, also published as JSON Schema by the SDK."""

from typing import Literal
from pydantic import BaseModel

Camera = Literal["Audience", "Wide", "Orbit", "Harbor", "Stage View"]

Kind = Literal[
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
    "Kamuro",
    "Dahlia",
    "Pistil",
    "Spider",
    "Flame Burst",
    "Flame Column",
]


class VisualCue(BaseModel):
    id: str
    kind: str
    start: int
    duration: int
    track: int
    x: float
    y: float
    z: float
    width: float = 0.85
    size: float
    color: str
    end_color: str
    seed: int
    group: str


class MusicAnalysis(BaseModel):
    bpm: float
    beats: list[int]
    onsets: list[int]
    sections: list[int]


class Show(BaseModel):
    version: int
    name: str
    fps: int
    cues: list[VisualCue]
    effects: dict
    markers: list[dict]
    revision: str
    minimum_end: int
    environment: Literal["Night", "Dusk", "Day"]
    camera: Camera
    quality: Literal["Preview", "Cinema"]
    smoke_density: float
    smoke_drift: float
    exposure: float
    glow: float
    shutter: float
    wind: float
    smoke: bool
    audio_start: int
    audio_in: int
    audio_out: int
    audio: str | None
    analysis: MusicAnalysis | None


class Timeline(BaseModel):
    fps: int
    cues: list[VisualCue]


class FileResult(BaseModel):
    path: str


class Validation(BaseModel):
    valid: bool
    cue_count: int | None = None
    version: int | None = None
    errors: list[str] = []


class Effects(BaseModel):
    effects: list[str]


class Collections(BaseModel):
    collections: list[str]
