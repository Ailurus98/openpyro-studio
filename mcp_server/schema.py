"""Typed MCP outputs, also published as JSON Schema by the SDK."""

from typing import Literal
from pydantic import BaseModel

Camera = Literal["Audience", "Wide", "Orbit", "Harbor", "Stage View", "Waterfront"]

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
    "Gold Fan",
    "Silver Arches",
    "Waterfall Shell",
    "Brocade Crown",
    "Flame Burst",
    "Flame Column",
    "Nishiki Kamuro",
    "Horse Tail",
    "Brocade Rain",
    "Silver Cascade",
    "Weeping Palm",
    "Ghost Shell",
    "Ghost Ring",
    "Double Ghost",
    "Fireflies",
    "Firefly Spiral",
    "Saturn",
    "Double Halo",
    "Orbitals",
    "Atom",
    "Corkscrew",
    "Bee Swarm",
    "Falling Leaves",
    "Spinners",
    "Serpents",
    "Dragon Tails",
    "Multi Break",
    "Split Stars",
    "Bouquet",
    "Cluster Pearls",
    "Crackle Cloud",
    "Pixel Heart",
    "Pixel Star",
    "Smiley",
    "Lotus",
    "Butterfly",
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
    gravity: float = 1
    drag: float = 1
    ember_life: float = 1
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
    physics: dict = {}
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
    view_mode: Literal["Designer", "Photographic"] = "Designer"
    ember_density: float = 0.85
    irregularity: float = 0.82
    turbulence: float = 0.65
    afterglow: float = 2.4
    humidity: float = 0.38
    aerosol: float = 0.3
    sky_glow: float = 0.32
    visibility: float = 0.8
    cloud_cover: float = 0.2
    lens_mm: float = 0
    iso: float = 400
    latitude: float = 5
    highlight_color: float = 0.54
    grain: float = 0.18
    halation: float = 0.14
    diffraction: float = 0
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
