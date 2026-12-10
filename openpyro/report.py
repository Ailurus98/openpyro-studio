"""Printable timeline of virtual effects and music markers."""

from html import escape
from .design import marker_rows


def timestamp(frame, fps):
    seconds, ms = divmod(round((frame - 1) * 1000 / fps), 1000)
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes:02d}:{seconds:02d}.{ms:03d}"


def cue_sheet(show, audio_end=None):
    fps = show["fps"]
    rows = []
    for cue in show["cues"]:
        duration = f"{cue['duration']} f · {cue['duration'] / fps:.3f} s"
        rows.append((cue["start"], cue["track"], cue["kind"], duration, cue["group"]))
    markers = {}
    for frame, label, key in marker_rows(show, audio_end or 0):
        markers.setdefault(frame, []).append(label)
    for frame, labels in markers.items():
        rows.append((frame, 0, " · ".join(labels), "", "Music"))
    body = []
    for frame, track, name, duration, group in sorted(rows):
        cells = (timestamp(frame, fps), frame, name, duration, track or "—", group)
        kind = "cue" if track else "music"
        body.append(
            f'<tr class="{kind}">'
            + "".join(f"<td>{escape(str(v))}</td>" for v in cells)
            + "</tr>"
        )
    heading = escape(
        show["name"] + (" · " + show["revision"] if show.get("revision") else "")
    )
    audio = escape(show["audio"] or "Silent show")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>{heading} · Visual cue sheet</title>
<style>
@page {{size:landscape;margin:14mm}}
body{{font:14px system-ui,sans-serif;color:#172835;padding:2% 4%;margin:auto;max-width:1140px}}
header{{border-top:5px solid #007574;padding-top:16px}}
h1{{font-size:30px;margin:6px 0}}small{{letter-spacing:2px;font-weight:bold;color:#006863}}
p{{color:#435766}}table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}
td,th{{text-align:left;border-bottom:1px solid #cddadf;padding:8px;overflow-wrap:anywhere}}
td:first-child,td:nth-child(4){{white-space:nowrap}}th{{border-block:2px solid #213d52}}
.music{{background:#ebf7f6;color:#126461;font-size:.9em}}tr{{break-inside:avoid}}
@media print{{body{{font-size:10pt;padding:0}}thead{{display:table-header-group}}td{{padding:4px}}}}
</style><body><header><small>OPENPYRO FIREWORKS STUDIO · VISUAL CUE SHEET</small>
<h1>{heading}</h1><p>{len(show["cues"])} visual cues · {fps} fps · {audio} · {len(markers)} music marker times</p></header>
<table><thead><tr><th>Time (min:sec.ms)</th><th>Frame</th><th>Effect or marker</th><th>Duration</th><th>Track</th><th>Group</th></tr></thead>
<tbody>{"".join(body)}</tbody></table><p>Frame 1 starts at 00:00.000. Track numbers refer to the visual timeline.</p></body></html>"""
