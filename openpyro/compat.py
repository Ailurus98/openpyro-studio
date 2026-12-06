"""Blender RNA feature probes shared by the two supported LTS branches."""

import bpy

fields = bpy.types.Strip.bl_rna.properties
START = "left_handle" if "left_handle" in fields else "frame_final_start"
END = "right_handle" if "right_handle" in fields else "frame_final_end"
DURATION = "duration" if "duration" in fields else "frame_final_duration"
CONTENT_START = "content_start" if "content_start" in fields else "frame_start"


LEFT_TRIM = (
    "left_handle_offset" if "left_handle_offset" in fields else "frame_offset_start"
)
RIGHT_TRIM = (
    "right_handle_offset" if "right_handle_offset" in fields else "frame_offset_end"
)


def new_sound(strips, path, channel, p):
    strip = strips.new_sound(
        "Soundtrack", str(path), channel, p["audio_start"] - p["audio_in"]
    )
    setattr(strip, LEFT_TRIM, p["audio_in"])
    setattr(strip, RIGHT_TRIM, p["audio_out"])
    strip.show_waveform = True
    return strip


def set_input(mod, identifier, value):
    if hasattr(mod, "properties"):
        getattr(mod.properties.inputs, identifier).value = value
    else:
        mod[identifier] = value


def input_driver(mod, identifier):
    if hasattr(mod, "properties"):
        return getattr(mod.properties.inputs, identifier).driver_add("value").driver
    return mod.driver_add('["' + identifier + '"]').driver


def start(strip):
    return getattr(strip, START)


def end(strip):
    return getattr(strip, END)


def duration(strip):
    return getattr(strip, DURATION)


def new_strip(strips, c):
    params = strips.bl_rna.functions["new_effect"].parameters
    span = (
        {"length": c["duration"]}
        if "length" in params
        else {"frame_end": c["start"] + c["duration"]}
    )
    return strips.new_effect(
        c["kind"] + " • " + c["id"][:5], "COLOR", c["track"] + 1, c["start"], **span
    )
