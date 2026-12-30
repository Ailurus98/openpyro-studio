"""Run with python -m mcp_server.server or openpyro-mcp."""

import json
import os
import time
import uuid
from pathlib import Path
from typing import Literal
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field

from .schema import (
    Camera,
    Show,
    Timeline,
    FileResult,
    Validation,
    Effects,
    Collections,
)

app = MCPServer("OpenPyro Fireworks Studio", version="8.1.0")


class CueChanges(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: str | None = None
    start: int | None = Field(None, ge=1, le=21600)
    duration: int | None = Field(None, ge=4, le=1200)
    track: int | None = Field(None, ge=1, le=48)
    seed: int | None = Field(None, ge=0, le=2147483647)
    x: float | None = Field(None, ge=-100, le=100)
    y: float | None = Field(None, ge=-100, le=100)
    z: float | None = Field(None, ge=-100, le=100)
    gravity: float | None = Field(None, ge=0, le=3)
    drag: float | None = Field(None, ge=0.1, le=3)
    ember_life: float | None = Field(None, ge=0.2, le=1.5)
    width: float | None = Field(None, ge=0.05, le=12)
    size: float | None = Field(None, ge=0.1, le=30)
    color: str | None = Field(None, pattern="^#[0-9A-Fa-f]{6}$")
    end_color: str | None = Field(None, pattern="^#[0-9A-Fa-f]{6}$")
    group: str | None = Field(None, min_length=1, max_length=80)


def call(op, **args):
    session = os.environ.get("OPENPYRO_SESSION")
    if not session:
        raise ToolError(
            "Start MCP in Blender, then set OPENPYRO_SESSION to the copied folder"
        )
    folder = Path(session)
    if not (folder / "capability").is_file():
        raise ToolError(
            "Session has ended. Copy the current session path from Blender."
        )
    key = uuid.uuid4().hex
    tmp = folder / (key + ".tmp")
    req, reply = tmp.with_suffix(".request"), tmp.with_suffix(".reply")
    timeout = (
        1800 if op in ("render_animation", "export_video", "render_preview") else 60
    )
    until = time.monotonic() + timeout
    try:
        tmp.write_text(
            json.dumps(
                dict(
                    token=(folder / "capability").read_text(),
                    op=op,
                    args=args,
                    deadline=time.time() + timeout,
                )
            ),
            encoding="utf8",
        )
        tmp.replace(req)
        while time.monotonic() < until and folder.exists():
            if reply.exists():
                result = json.loads(reply.read_text(encoding="utf8"))
                if not result["ok"]:
                    raise ToolError(result["error"])
                return result["value"]
            time.sleep(0.05)
        raise ToolError("Blender did not reply. Inspect project state before retrying.")
    finally:
        for file in (tmp, reply):
            file.unlink(missing_ok=True)


@app.tool()
def create_project(name: str = "Untitled show", fps: int = 24) -> Show:
    """Create and activate a separate Blender show scene."""
    return call("create_project", name=name, fps=fps)


@app.tool()
def add_visual_effect(
    kind: str,
    start: int = 1,
    track: int = 1,
    duration: int = 56,
    seed: int = 1,
    x: float = 0,
    y: float = 0,
    z: float = 6,
    size: float = 4,
    gravity: float = 1,
    drag: float = 1,
    ember_life: float = 1,
    width: float = 0.85,
    color: str = "#ff9971",
    end_color: str = "#ffd781",
    group: str = "Main",
) -> Show:
    """Add one deterministic virtual cue. Time is in frames starting at one."""
    return call("add_visual_effect", **locals())


@app.tool()
def modify_visual_effect(cue_id: str, changes: CueChanges) -> Show:
    """Update the specified cue, preserving unspecified fields."""
    return call(
        "modify_visual_effect",
        cue_id=cue_id,
        changes=changes.model_dump(exclude_none=True),
    )


@app.tool()
def remove_visual_effect(cue_id: str, confirm: bool) -> Show:
    """Remove a cue after the user approves this specific edit in Blender."""
    return call("remove_visual_effect", **locals())


@app.tool()
def edit_visual_sequence(
    cue_ids: list[str], changes: CueChanges, duplicate: bool = False
) -> Show:
    """Apply changes to multiple cues atomically. Copies begin after their originals."""
    return call(
        "edit_visual_sequence",
        cue_ids=cue_ids,
        changes=changes.model_dump(exclude_none=True),
        duplicate=duplicate,
    )


@app.tool()
def import_audio(filename: str, start: int = 1) -> Show:
    """Attach an audio file already in the exchange folder to channel one."""
    return call("import_audio", filename=filename, start=start)


@app.tool()
def generate_virtual_choreography(every: int = 4) -> Show:
    """Add cues every N detected beats and preserve existing cues."""
    return call("generate_virtual_choreography", every=every)


@app.tool()
def configure_camera(camera: Camera) -> Show:
    """Select the perspective or an animated orbit."""
    return call("configure_camera", camera=camera)


@app.tool()
def configure_environment(
    environment: Literal["Night", "Dusk", "Day"],
    wind: float | None = None,
    smoke: bool | None = None,
    smoke_density: float | None = None,
    smoke_drift: float | None = None,
    exposure: float | None = None,
    glow: float | None = None,
    shutter: float | None = None,
    view_mode: Literal["Designer", "Photographic"] | None = None,
    ember_density: float | None = None,
    irregularity: float | None = None,
    turbulence: float | None = None,
    afterglow: float | None = None,
    humidity: float | None = None,
    aerosol: float | None = None,
    sky_glow: float | None = None,
    visibility: float | None = None,
    cloud_cover: float | None = None,
    lens_mm: float | None = None,
    iso: float | None = None,
    latitude: float | None = None,
    highlight_color: float | None = None,
    grain: float | None = None,
    halation: float | None = None,
    diffraction: float | None = None,
    physics: dict | None = None,
) -> Show:
    """Set environment and optional validated physics controls. Pass {} to reset physics."""
    return call("configure_environment", **locals())


@app.tool()
def configure_quality(quality: Literal["Preview", "Cinema"]) -> Show:
    """Choose interactive or offline render settings."""
    return call("configure_quality", quality=quality)


@app.tool()
def render_preview(frame: int) -> FileResult:
    """Render a PNG at a frame and return its new local path."""
    return call("render_preview", frame=frame)


@app.tool()
def load_project(filename: str) -> Show:
    """Open an exchange-folder .opyro archive in a new scene."""
    return call("load_project", filename=filename)


@app.tool()
def export_collection(name: str, cue_ids: list[str]) -> FileResult:
    """Save selected visual cues as a reusable .opreset collection."""
    return call("export_collection", name=name, cue_ids=cue_ids)


@app.tool()
def place_collection(filename: str, start: int, track: int = 1) -> Show:
    """Place a library collection at a frame and track as one undoable edit."""
    return call("place_collection", filename=filename, start=start, track=track)


def query(name, description):
    def run() -> Show:
        return call(name)

    run.__name__ = name
    run.__doc__ = description
    run.__annotations__["return"] = {
        "inspect_timeline": Timeline,
        "list_visual_effects": Effects,
        "validate_project": Validation,
        "save_project": FileResult,
        "render_animation": FileResult,
        "export_video": FileResult,
        "export_cue_sheet": FileResult,
        "export_storyboard": FileResult,
        "list_collections": Collections,
    }.get(name, Show)
    app.tool()(run)


for name, description in {
    "inspect_project": "Read the complete current project.",
    "inspect_timeline": "Read cues in chronological order.",
    "list_visual_effects": "List supported procedural effect families.",
    "analyze_music": "Detect onsets, approximate beats, tempo and energy sections.",
    "validate_project": "Check the complete show and timeline constraints.",
    "render_animation": "Render the timeline to a new folder of PNG frames.",
    "export_video": "Encode the show to an MP4 with Blender FFmpeg.",
    "save_project": "Save a new portable archive including its soundtrack.",
    "list_collections": "List reusable cue collections from the exchange folder.",
    "export_cue_sheet": "Write a printable visual timeline and music markers to HTML.",
    "export_storyboard": "Render representative frames to an illustrated local HTML storyboard.",
    "undo_operation": "Undo the last Studio edit after in-editor authorization.",
    "redo_operation": "Redo the latest undone Studio edit after in-editor authorization.",
}.items():
    query(name, description)


def resource(name, op):
    def get() -> str:
        return json.dumps(call(op), indent=2)

    app.resource("openpyro://studio/" + name, name=name, mime_type="application/json")(
        get
    )


for name, op in {
    "project": "inspect_project",
    "timeline": "inspect_timeline",
    "library": "list_visual_effects",
    "audio": "audio_analysis",
    "scene": "scene_metadata",
    "render": "render_configuration",
    "guide": "documentation",
    "validation": "validate_project",
}.items():
    resource(name, op)


@app.prompt()
def music_show() -> str:
    """Design a show around a soundtrack."""
    return "Inspect the project. Import the selected audio and analyze its pulse. Generate cues every fourth beat, review the timeline and render a preview."


@app.prompt()
def cinematic_presentation() -> str:
    """Prepare a cinematic virtual presentation."""
    return "Inspect the show, choose the Orbit camera and Cinema quality. Render a representative frame, validate, then export the approved presentation."


@app.prompt()
def refine_choreography() -> str:
    """Refine an existing sequence."""
    return "Review the timeline and audio analysis. Identify crowded tracks, propose specific timing or palette edits and apply the chosen changes as a batch."


def main():
    app.run(transport="stdio")


if __name__ == "__main__":
    main()
