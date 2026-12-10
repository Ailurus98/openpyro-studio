"""Read-only revision comparison and portable visual review packages."""

import json
import re
import uuid
import zipfile
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from . import model, design, report


def read_archive(path):
    with zipfile.ZipFile(path) as z:
        if (
            len(z.infolist()) > 2
            or z.getinfo("project.json").file_size > design.MAX_DOC
        ):
            raise ValueError("Invalid show archive")
        return model.validate(json.loads(z.read("project.json")))


def changes(previous, current, label):
    old = {c["id"]: c for c in previous["cues"]}
    new = {c["id"]: c for c in current["cues"]}
    rows = []

    def describe(c, p):
        if not c:
            return "—"
        return f"{c['kind']} · {report.timestamp(c['start'], p['fps'])} · frame {c['start']} · track {c['track']}"

    for uid in sorted(
        old.keys() | new.keys(), key=lambda k: (new.get(k) or old[k])["start"]
    ):
        a, b = old.get(uid), new.get(uid)
        tags = []
        if not a:
            tags = ["Added"]
        elif not b:
            tags = ["Removed"]
        else:
            if (
                a["start"] != b["start"]
                or a["track"] != b["track"]
                or previous["fps"] != current["fps"]
            ):
                tags.append("Moved")
            edits = [k for k in a if k not in ("start", "track") and a[k] != b[k]]
            if previous["effects"].get(a["kind"]) != current["effects"].get(b["kind"]):
                edits.append("layers")
            if edits:
                tags.append("Edited (" + ", ".join(edits) + ")")
        if tags:
            cells = [" · ".join(tags), describe(a, previous), describe(b, current)]
            rows.append(
                "<tr>" + "".join("<td>" + escape(s) + "</td>" for s in cells) + "</tr>"
            )
    return f"""<!doctype html><meta charset="utf-8"><title>Changes · {escape(label)}</title>
    <style>body{{margin:5%;font:16px system-ui;color:#152538}}td,th{{border-bottom:1px solid #aaa;padding:12px;text-align:left}}td:first-child{{font-weight:650;color:#007165}}</style>
    <h1>Visual changes · {escape(label)}</h1><p>{len(rows)} changed cues. Cues are matched by saved ID.</p>
    <table><tr><th>Change</th><th>Earlier · {escape(previous["name"])}</th><th>Current · {escape(current["name"])}</th></tr>{"".join(rows)}</table>"""


def export(scene, p, label, previous=None, include_audio=False):
    from . import service

    model.title(label)
    slug = re.sub(r"[^\w-]+", "-", label).strip("-")[:48]
    if not slug:
        raise ValueError("Supply a revision label with letters or numbers")
    if scene.render.fps != p["fps"] or scene.render.fps_base != 1:
        raise ValueError("Restore the show frame rate and set FPS base to 1")
    prior = read_archive(previous) if previous else None
    end = service.audio_end(scene)
    copy = dict(p, revision=label, minimum_end=scene.frame_end)
    sound = bool(include_audio is True and p["audio"])
    if p["audio"] and not sound:
        markers = [
            dict(
                name=name, source=f, id=uuid.uuid4().hex, beat=key.startswith("beats/")
            )
            for f, name, key in design.marker_rows(p, end)
        ]
        copy.update(
            audio=None,
            analysis=None,
            audio_start=1,
            audio_in=0,
            audio_out=0,
            markers=markers,
        )
    model.validate(copy)
    dest = service.fresh(slug + "-Review", ".zip")
    with TemporaryDirectory(dir=service.exchange()) as folder:
        folder = Path(folder)
        archive = folder / (slug + ".opyro")
        service.write_archive(copy, archive)
        sheet = report.cue_sheet(copy, end)
        start, frame, step = scene.frame_start, scene.frame_current, scene.frame_step
        try:
            scene.frame_start = 1
            scene.frame_step = 1
            video = folder / (slug + ".mp4")
            service.video(scene, include_audio=sound, path=video)
        finally:
            scene.frame_start = start
            scene.frame_step = step
            scene.frame_set(frame)
        temp = folder / "review.zip"
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(video, video.name)
            z.write(archive, archive.name)
            z.writestr(slug + "-Cues.html", sheet)
            if prior:
                z.writestr(slug + "-Changes.html", changes(prior, copy, label))
        temp.replace(dest)
    return {"path": str(dest)}
