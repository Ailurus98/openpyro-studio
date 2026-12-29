"""Single main-thread entry point for GUI and bridge commands."""

import html
import json
import os
import re
import uuid
import zipfile
from collections import deque
from copy import deepcopy
from pathlib import Path

import bpy

from . import compat, design, model, music, physics, review, visuals

KEY = "openpyro_project"
history = {}
MAX_AUDIO = 128 * 1024**2


def exchange():
    base = os.environ.get("OPENPYRO_EXCHANGE") or bpy.utils.user_resource(
        "DATAFILES", path="OpenPyro", create=True
    )
    root = Path(base).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def asset(name, suffixes):
    if not isinstance(name, str) or not re.fullmatch(
        r"[\w -]{1,90}\.[A-Za-z0-9]{1,8}", name
    ):
        raise ValueError("Use a simple file name in the exchange folder")
    p = exchange() / name
    if (
        p.suffix.lower() not in suffixes
        or p.is_symlink()
        or p.resolve().parent != exchange()
    ):
        raise ValueError("Unsupported asset or location")
    return p


def fresh(label, ext):
    return exchange() / (label + "-" + uuid.uuid4().hex[:12] + ext)


def strips(scene):
    ed = scene.sequence_editor
    return {s["openpyro_id"]: s for s in ed.strips if "openpyro_id" in s}


def audio_end(scene):
    return next(
        (
            compat.end(s)
            for s in scene.sequence_editor.strips
            if s.get("openpyro_audio")
        ),
        None,
    )


def refresh_markers(scene, p):
    for marker in list(scene.timeline_markers):
        if marker.name.startswith("OP • ") and not marker.camera:
            scene.timeline_markers.remove(marker)
    for frame, name, key in design.marker_rows(p, audio_end(scene) or 0):
        if not key.startswith("onsets/"):
            scene.timeline_markers.new("OP • " + name, frame=frame)
    scene.frame_end = max(
        [p["minimum_end"], p["fps"] * 3]
        + [compat.end(s) - 1 for s in scene.sequence_editor.strips]
        + ([m["source"] for m in p["markers"]] if not p["audio"] else [])
    )
    tail = round(p.get("physics", {}).get("tail", 0) * p["fps"])
    if tail:
        scene.frame_end = min(model.LAST_FRAME, scene.frame_end + tail)


def read(scene):
    if KEY not in scene:
        raise ValueError("Create or open a show first")
    p = model.validate(json.loads(scene[KEY]))
    # Capture native moves, trims, duplicates and removals as a single show edit.
    original = {c["id"]: c for c in p["cues"]}
    ordered = {}
    copies = []
    for strip in scene.sequence_editor.strips:
        uid = strip.get("openpyro_id")
        if not uid:
            continue
        if uid not in original:
            raise ValueError(
                "This strip comes from another show. Import it as a collection."
            )
        c = dict(
            original[uid],
            start=compat.start(strip),
            duration=compat.duration(strip),
            track=strip.channel - 1,
        )
        if uid in ordered:
            c["id"] = uuid.uuid4().hex
            copies.append((strip, c))
        else:
            ordered[uid] = c
    q = dict(
        p, cues=[ordered[k] for k in original if k in ordered] + [c for _, c in copies]
    )
    audio = next(
        (s for s in scene.sequence_editor.strips if s.get("openpyro_audio")), None
    )
    if audio:
        q.update(
            audio_start=compat.start(audio),
            audio_in=int(getattr(audio, compat.LEFT_TRIM)),
            audio_out=int(getattr(audio, compat.RIGHT_TRIM)),
        )
    elif p["audio"] is not None:
        q.update(
            audio=None,
            analysis=None,
            audio_start=1,
            audio_in=0,
            audio_out=0,
            markers=[
                dict(m, source=p["audio_start"] + m["source"] - 1 - p["audio_in"])
                for m in p["markers"]
                if 1
                <= p["audio_start"] + m["source"] - 1 - p["audio_in"]
                <= model.LAST_FRAME
            ],
        )
    model.validate(q)
    if q != p:
        if copies:
            with physics.configure(**q["physics"]):
                for obj in scene.objects:
                    if obj.get("openpyro_id") in ordered:
                        physics.spend(int(obj.get("openpyro_embers", 0)))
                for strip, c in copies:
                    strip["openpyro_id"] = c["id"]
                    visuals.make_visual(scene, c, strip, q["effects"])
        for obj in list(scene.objects):
            uid = obj.get("openpyro_id")
            if uid in original and uid not in ordered:
                visuals.drop_visual(obj)
        scene[KEY] = json.dumps(q, separators=(",", ":"))
        refresh_markers(scene, q)
        past, future = history.setdefault(
            scene.session_uid, (deque(maxlen=40), deque(maxlen=40))
        )
        past.append(p)
        future.clear()
    return q


@physics.show_scope
def sync(scene, p, old=None):
    by_id = strips(scene)
    objects = {o["openpyro_id"]: o for o in scene.objects if "openpyro_id" in o}
    before = {c["id"]: c for c in old["cues"]} if old else {}
    next_ids = {c["id"] for c in p["cues"]}
    ed = scene.sequence_editor
    scene.render.fps = p["fps"]
    scene["openpyro_photographic"] = p["view_mode"] == "Photographic"
    scene["openpyro_ember_density"] = (
        p["ember_density"] if p["view_mode"] == "Photographic" else 0.0
    )
    scene["openpyro_wind"] = p["wind"]
    scene["openpyro_variation"] = p["irregularity"]
    scene["openpyro_turbulence"] = p["turbulence"]
    scene["openpyro_waterfront"] = p["camera"] == "Waterfront"
    refresh_motion = old and (
        any(
            old.get(k) != p[k]
            for k in (
                "physics",
                "irregularity",
                "turbulence",
                "view_mode",
                "ember_density",
                "wind",
                "fps",
            )
        )
        or (old["camera"] == "Waterfront") != scene["openpyro_waterfront"]
    )
    # Incremental edits must count surviving caches against the same cap.
    if old and not refresh_motion:
        for cue in p["cues"]:
            key = cue["id"]
            if key in objects and key in by_id and before.get(key) == cue:
                physics.spend(int(objects[key].get("openpyro_embers", 0)))
    # Remove changed strips first so valid batch moves can exchange occupied slots.
    for uid in set(by_id) | set(objects):
        if uid in next_ids and uid in before:
            continue
        if uid in objects:
            visuals.drop_visual(objects.pop(uid))
        if uid in by_id:
            ed.strips.remove(by_id.pop(uid))
    for c in p["cues"]:
        key = c["id"]
        if (
            key in before
            and before[key] == c
            and key in objects
            and key in by_id
            and old["effects"].get(c["kind"]) == p["effects"].get(c["kind"])
        ):
            if (
                refresh_motion
                and c["kind"] in model.KINDS
                and (
                    c["kind"] in visuals.simulation.PROFILES
                    or p["view_mode"] == "Photographic"
                    or old["view_mode"] == "Photographic"
                )
            ):
                visuals.drop_visual(objects[key])
                objects[key] = visuals.make_visual(scene, c, by_id[key], p["effects"])
            continue
        if key in objects:
            visuals.drop_visual(objects.pop(key))
        if key in by_id:
            ed.strips.remove(by_id.pop(key))
    for c in p["cues"]:
        if c["id"] in objects and c["id"] in by_id:
            continue
        s = compat.new_strip(ed.strips, c)
        s["openpyro_id"] = c["id"]
        s.color = visuals.linear(c["color"])[:3]
        s.color_tag = "COLOR_%02d" % (1 + (c["track"] - 1) % 9)
        s.blend_alpha = 0
        visuals.make_visual(scene, c, s, p["effects"])
    if not old or any(
        old[k] != p[k] for k in ("audio", "audio_start", "audio_in", "audio_out")
    ):
        for s in list(ed.strips):
            if s.get("openpyro_audio"):
                ed.strips.remove(s)
        if p["audio"]:
            path = asset(p["audio"], {".wav", ".mp3", ".ogg", ".flac"})
            if not path.is_file() or path.stat().st_size > MAX_AUDIO:
                raise ValueError("Audio file is missing or too large")
            s = compat.new_sound(ed.strips, path, 1, p)
            s["openpyro_audio"] = True
            if compat.end(s) > model.LAST_FRAME + 1:
                raise ValueError("Audio exceeds project length")
    refresh_markers(scene, p)
    visuals.configure(scene, p)
    scene[KEY] = json.dumps(p, separators=(",", ":"))
    scene.frame_set(scene.frame_current)
    for area in bpy.context.screen.areas if bpy.context.screen else ():
        area.tag_redraw()


def new_scene(p):
    p = model.validate(p)
    scene = bpy.data.scenes.new(p["name"])
    try:
        visuals.setup(scene)
        if p["camera"] == "Waterfront":
            scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
        sync(scene, p)
    except Exception:
        bpy.data.scenes.remove(scene)
        raise
    bpy.context.window.scene = scene
    return p


def timeline(p):
    return sorted(p["cues"], key=lambda c: (c["start"], c["track"], c["id"]))


def commit(scene, previous, candidate):
    model.validate(candidate)
    try:
        sync(scene, candidate, previous)
    except Exception:
        sync(scene, previous)
        raise


def packed_sound():
    scene = bpy.context.scene
    if scene.sequence_editor:
        for s in scene.sequence_editor.strips:
            if s.get("openpyro_audio") and s.sound and s.sound.packed_file:
                return s.sound.packed_file
    return None


def soundtrack(p):
    path = asset(p["audio"], {".wav", ".mp3", ".ogg", ".flac"})
    packed = packed_sound()
    if packed is not None:
        import hashlib

        data = packed.data
        target = exchange() / (
            "Packed-" + hashlib.sha256(data).hexdigest()[:24] + path.suffix.lower()
        )
        if not target.exists():
            target.write_bytes(data)
        return target
    return path


def save(p):
    return write_archive(p, fresh("Show", ".opyro"))


def write_archive(p, path):
    payload = json.dumps(p, separators=(",", ":")).encode()
    if len(payload) > design.MAX_DOC:
        raise ValueError("Project exceeds the 16 MiB document limit")
    try:
        with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as z:
            z.writestr("project.json", payload)
            if p["audio"]:
                z.write(soundtrack(p), "audio/" + p["audio"])
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return {"path": str(path)}


def load(filename):
    with zipfile.ZipFile(asset(filename, {".opyro"})) as z:
        if (
            len(z.infolist()) > 2
            or z.getinfo("project.json").file_size > design.MAX_DOC
        ):
            raise ValueError("Invalid project archive")
        p = model.validate(json.loads(z.read("project.json")))
        if p["audio"]:
            info = z.getinfo("audio/" + p["audio"])
            if info.file_size > MAX_AUDIO:
                raise ValueError("Audio file too large")
            path = fresh("Audio", Path(p["audio"]).suffix)
            path.write_bytes(z.read(info))
            p["audio"] = path.name
    return new_scene(p)


def video(scene, include_audio=True, path=None):
    p = read(scene)
    mix = bpy.data.scenes.new("OpenPyro • delivery")
    try:
        for key in (
            "fps",
            "fps_base",
            "resolution_x",
            "resolution_y",
            "resolution_percentage",
            "pixel_aspect_x",
            "pixel_aspect_y",
        ):
            setattr(mix.render, key, getattr(scene.render, key))
        mix.frame_start, mix.frame_end = scene.frame_start, scene.frame_end
        mix.render.engine = scene.render.engine
        mix.render.compositor_device = scene.render.compositor_device
        mix.render.use_sequencer = True
        ed = mix.sequence_editor_create()
        picture = ed.strips.new_scene("Picture", scene, 1, scene.frame_start)
        picture.volume = 0
        if include_audio and p["audio"]:
            compat.new_sound(ed.strips, soundtrack(p), 2, p)
        rs = mix.render
        if hasattr(rs.image_settings, "media_type"):
            rs.image_settings.media_type = "VIDEO"
        rs.image_settings.file_format = "FFMPEG"
        rs.ffmpeg.format, rs.ffmpeg.codec, rs.ffmpeg.audio_codec = (
            "MPEG4",
            "H264",
            "AAC",
        )
        if not include_audio:
            rs.ffmpeg.audio_codec = "NONE"
        path = path or fresh("Show", ".mp4")
        rs.filepath = str(path)
        bpy.ops.render.render(animation=True, scene=mix.name)
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError("Blender did not finish encoding the movie")
        return {"path": str(path)}
    finally:
        bpy.data.scenes.remove(mix)


def render(scene, op, frame=None):
    rs = scene.render
    snapshot = (
        rs.filepath,
        rs.image_settings.file_format,
        rs.ffmpeg.format,
        rs.ffmpeg.codec,
        rs.ffmpeg.audio_codec,
        scene.frame_current,
    )
    media = getattr(rs.image_settings, "media_type", None)
    try:
        if media is not None:
            rs.image_settings.media_type = "VIDEO" if op == "export_video" else "IMAGE"
        if op == "render_preview":
            scene.frame_set(
                model.integer(
                    scene.frame_current if frame is None else frame,
                    1,
                    model.LAST_FRAME,
                    "frame",
                )
            )
            path = fresh("Preview", ".png")
            rs.image_settings.file_format = "PNG"
            rs.filepath = str(path)
            bpy.ops.render.render(write_still=True, scene=scene.name)
        elif op == "export_video":
            return video(scene)
        else:
            path = fresh("Frames", "")
            path.mkdir()
            rs.image_settings.file_format = "PNG"
            rs.filepath = str(path / "frame-")
            bpy.ops.render.render(animation=True, scene=scene.name)
        return {"path": str(path)}
    finally:
        if media is not None:
            rs.image_settings.media_type = media
        (
            rs.filepath,
            rs.image_settings.file_format,
            rs.ffmpeg.format,
            rs.ffmpeg.codec,
            rs.ffmpeg.audio_codec,
            f,
        ) = snapshot
        scene.frame_set(f)


def execute(op, args=None):
    a = dict(args or {})
    scene = bpy.context.scene
    if op == "list_visual_effects":
        return {
            "effects": list(model.KINDS)
            + (list(read(scene)["effects"]) if KEY in scene else [])
        }
    if op == "create_project":
        return new_scene(model.project(**a))
    if op == "load_project":
        return load(**a)
    if op == "documentation":
        return {
            "guide": "Create a show, add cues on tracks 1-48, scrub the playhead and render. Frames start at 1. Save .opyro archives in the exchange folder.",
            "exchange": str(exchange()),
        }
    if op == "validate_project":
        try:
            p = read(scene)
            return {"valid": True, "cue_count": len(p["cues"]), "version": p["version"]}
        except (ValueError, TypeError, KeyError) as error:
            return {"valid": False, "errors": [str(error)]}
    if op == "list_collections":
        return {
            "collections": sorted(
                f.name for f in exchange().glob("*.opreset") if not f.is_symlink()
            )
        }
    p = read(scene)
    if op == "export_review":
        return review.export(scene, p, **a)
    if op == "preview_rehearsal":
        return design.timeline_preview(p, a["document"])
    if op == "export_collection":
        ids = a["cue_ids"]
        model.change(deepcopy(p), ids, {})
        doc = model.project(a["name"], p["fps"])
        doc["cues"] = [c for c in p["cues"] if c["id"] in ids]
        slug = re.sub(r"[^\w -]", "", doc["name"])[:55].strip() or "Collection"
        doc["effects"] = {
            c["kind"]: p["effects"][c["kind"]]
            for c in doc["cues"]
            if c["kind"] in p["effects"]
        }
        file = fresh(slug, ".opreset")
        file.write_text(json.dumps(doc, indent=2), encoding="utf8")
        return {"path": str(file)}
    if op == "export_cue_sheet":
        from .report import cue_sheet

        end = next(
            (
                compat.end(s)
                for s in scene.sequence_editor.strips
                if s.get("openpyro_audio")
            ),
            None,
        )
        page = fresh("Cue-sheet", ".html")
        page.write_text(cue_sheet(p, end), encoding="utf8")
        return {"path": str(page)}
    if op == "export_storyboard":
        directory = fresh("Storyboard", "")
        directory.mkdir()
        cells = []
        frames = sorted(set(c["start"] + c["duration"] // 2 for c in p["cues"]))
        step = max(1, (len(frames) + 23) // 24)
        for f in frames[::step] or [scene.frame_current]:
            image = Path(render(scene, "render_preview", f)["path"])
            name = f"frame-{f:05}.png"
            image.replace(directory / name)
            caption = ", ".join(
                dict.fromkeys(
                    c["kind"]
                    for c in p["cues"]
                    if c["start"] <= f < c["start"] + c["duration"]
                )
            )
            cells.append(
                f'<figure><img src="{name}" alt="{html.escape(caption)}"><figcaption>Frame {f} · {html.escape(caption)}</figcaption></figure>'
            )
        heading = html.escape(p["name"])
        page = directory / "index.html"
        page.write_text(
            '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>'
            + heading
            + "</title><style>body{margin:5%;background:#10151d;color:#edf2f7;font:16px system-ui}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:1.5rem}figure{margin:0}img{width:100%}figcaption{padding:.6rem 0}</style><h1>"
            + heading
            + "</h1><main>"
            + "".join(cells)
            + "</main>",
            encoding="utf8",
        )
        return {"path": str(page)}
    if op == "inspect_project":
        return p
    if op == "inspect_timeline":
        return {"fps": p["fps"], "cues": timeline(p)}

    if op == "scene_metadata":
        return {
            "scene": scene.name,
            "frame": scene.frame_current,
            "camera": p["camera"],
            "environment": p["environment"],
        }
    if op == "render_configuration":
        return {
            "engine": scene.render.engine,
            "quality": p["quality"],
            "end": scene.frame_end,
            "fps": p["fps"],
        }
    if op == "audio_analysis":
        return {"audio": p["audio"], "analysis": p["analysis"]}
    if op == "save_project":
        return save(p)
    if op in ("render_preview", "render_animation", "export_video"):
        return render(scene, op, **a)
    past, future = history.setdefault(
        scene.session_uid, (deque(maxlen=40), deque(maxlen=40))
    )
    if op in ("undo_operation", "redo_operation"):
        src, dst = (past, future) if op == "undo_operation" else (future, past)
        if not src:
            raise ValueError("Show history is empty")
        commit(scene, p, src[-1])
        dst.append(p)
        return src.pop()
    q = deepcopy(p)
    if op == "save_effect":
        q["effects"][a["name"]] = deepcopy(a["layers"])
    elif op == "edit_marker":
        design.edit_marker(q, a, audio_end(scene))
    elif op == "snap_marker":
        marker = next(
            (
                f
                for f, _, key in design.marker_rows(p, audio_end(scene))
                if key == a["key"]
            ),
            None,
        )
        if marker is None:
            raise ValueError("Select a visible marker")
        model.change(q, [a["cue_id"]], {"start": marker})
    elif op == "apply_rehearsal":
        preview = design.timeline_preview(p, a["document"])
        if not preview["cues"]:
            raise ValueError("No recognized visual effects")
        q["cues"].extend(preview["cues"])
    elif op == "place_collection":
        path = asset(a["filename"], {".opreset"})
        if path.stat().st_size > design.MAX_DOC:
            raise ValueError("Collection too large")
        doc = model.validate(json.loads(path.read_text(encoding="utf8")))
        for name, layers in doc["effects"].items():
            if name in q["effects"] and q["effects"][name] != layers:
                raise ValueError("Conflicting effect name: " + name)
            q["effects"][name] = layers
        if not doc["cues"]:
            raise ValueError("Collection has no cues")
        first = min(c["start"] for c in doc["cues"])
        base = min(c["track"] for c in doc["cues"])
        ratio = q["fps"] / doc["fps"]
        for c in doc["cues"]:
            relative = c["start"] - first
            end = round((relative + c["duration"]) * ratio)
            c.update(
                id=uuid.uuid4().hex,
                start=a["start"] + round(relative * ratio),
                duration=max(4, end - round(relative * ratio)),
                track=a["track"] + c["track"] - base,
            )
            q["cues"].append(c)
    elif op == "add_visual_effect":
        q["cues"].append(model.cue(**a))
    elif op == "modify_visual_effect":
        model.change(q, [a["cue_id"]], a["changes"])
    elif op == "remove_visual_effect":
        if a.get("confirm") is not True:
            raise ValueError("Removal requires confirmation")
        model.change(q, [a["cue_id"]], {})
        q["cues"] = [c for c in q["cues"] if c["id"] != a["cue_id"]]
    elif op == "edit_visual_sequence":
        model.change(q, a["cue_ids"], a["changes"], a.get("duplicate", False))
    elif op == "configure_environment":
        q["environment"] = a["environment"]
        if a.get("physics") is not None:
            q["physics"] = a["physics"]
        for key in (
            "wind",
            "smoke",
            "smoke_density",
            "smoke_drift",
            "glow",
            "exposure",
            "shutter",
            *model.optics.DEFAULTS,
        ):
            if a.get(key) is not None:
                q[key] = a[key]
    elif op == "configure_camera":
        q["camera"] = a["camera"]
    elif op == "configure_quality":
        q["quality"] = a["quality"]
    elif op == "import_audio":
        path = asset(a["filename"], {".wav", ".mp3", ".flac", ".ogg"})
        if not path.is_file() or path.stat().st_size > MAX_AUDIO:
            raise ValueError("Place the audio file in the exchange folder first")
        for m in q["markers"]:
            m["source"] = max(
                1, m["source"] + p["audio_start"] - p["audio_in"] - a.get("start", 1)
            )
        q.update(
            audio=path.name,
            audio_start=a.get("start", 1),
            audio_in=0,
            audio_out=0,
            analysis=None,
        )
    elif op == "analyze_music":
        if not q["audio"]:
            raise ValueError("Import a soundtrack first")
        q["analysis"] = music.analyze(soundtrack(q), q["fps"])
    elif op == "generate_virtual_choreography":
        beats = (q["analysis"] or {}).get("beats", [])
        beats = sorted(
            set(beats) | {m["source"] for m in q["markers"] if m["beat"] and q["audio"]}
        )
        if not beats:
            raise ValueError("Analyze a soundtrack with a detectable pulse first")
        stride = model.integer(a.get("every", 4), 1, 64, "beat interval")
        picks = beats[::stride][: min(128, model.LIMIT - len(q["cues"]))]
        for i, beat in enumerate(picks):
            start = q["audio_start"] + beat - 1 - q["audio_in"]
            audio_strip = next(
                s for s in scene.sequence_editor.strips if s.get("openpyro_audio")
            )
            if start < q["audio_start"] or start >= compat.end(audio_strip):
                continue
            duration = min(48, model.LAST_FRAME - start + 1)
            if duration < 4:
                continue
            for track in range(1, model.optics.TRACKS + 1):
                if all(
                    c["track"] != track
                    or start + duration <= c["start"]
                    or start >= c["start"] + c["duration"]
                    for c in q["cues"]
                ):
                    q["cues"].append(
                        model.cue(
                            model.KINDS[i % 5],
                            start,
                            track=track,
                            duration=duration,
                            seed=i,
                            x=(-1, 0, 1)[i % 3] * 4,
                            color=model.COLORS[i % 5],
                            group="Music",
                        )
                    )
                    break
    else:
        raise ValueError("Unknown Studio command")
    commit(scene, p, q)
    past.append(p)
    future.clear()
    return q
