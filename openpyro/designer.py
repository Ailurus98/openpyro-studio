"""Scene-local layer editor, curve capture and deterministic thumbnail previews."""

import json
import math
from pathlib import Path

import bpy
import numpy as np
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from . import design, model, service, review


def choices(names):
    return [(s, s, "") for s in names]


class Layer(bpy.types.PropertyGroup):
    shape: EnumProperty(name="Shape", items=choices(design.SHAPES))
    brightness: FloatProperty(name="Spark brightness", default=1, min=0.1, max=4)
    profile: EnumProperty(
        name="Trail shape", items=choices(("Smooth", "Drooping", "Broken"))
    )
    spread: FloatProperty(name="Spread", min=0.05, max=3, default=1)
    tail: FloatProperty(name="Tail length", min=0.01, max=0.95, default=0.22)
    fade: FloatProperty(name="Fade", min=0.01, max=1, default=0.38)
    delay: FloatProperty(name="Delay fraction", min=0, max=0.9, default=0)
    color: FloatVectorProperty(
        name="Start", subtype="COLOR_GAMMA", min=0, max=1, default=(1, 0.6, 0.25)
    )
    end_color: FloatVectorProperty(
        name="End", subtype="COLOR_GAMMA", min=0, max=1, default=(1, 0.85, 0.6)
    )
    geometry: StringProperty()


class Editor(bpy.types.PropertyGroup):
    name_input: StringProperty(name="Effect name", default="Aurora", maxlen=55)
    layers: CollectionProperty(type=Layer)
    index: IntProperty(min=0)
    phase: FloatProperty(name="Preview", min=0, max=1, default=0.42, subtype="FACTOR")
    play: BoolProperty(name="Loop preview")
    curve: PointerProperty(
        name="Curve", type=bpy.types.Object, poll=lambda self, obj: obj.type == "CURVE"
    )
    motion: StringProperty(name="XYZ file", subtype="FILE_PATH")
    marker: StringProperty(name="Marker name", default="Accent", maxlen=80)
    selected: StringProperty()
    marker_page: IntProperty(name="Marker page", min=1, default=1)
    page: IntProperty(name="Page", min=1, default=1)
    timeline: StringProperty(name="Timeline", subtype="FILE_PATH")
    earlier: StringProperty(name="Earlier show", subtype="FILE_PATH")
    later: StringProperty(
        name="Later show",
        subtype="FILE_PATH",
        description="Leave empty to compare with the active show",
    )
    revision: StringProperty(name="Revision", default="R01", maxlen=48)
    cleared: BoolProperty(name="Audio cleared for this export", options={"SKIP_SAVE"})
    proposal: StringProperty(options={"SKIP_SAVE"})
    notice: StringProperty(options={"SKIP_SAVE"})


def curve_paths(obj, context):
    if not obj or obj.type != "CURVE":
        raise ValueError("Choose a Blender curve")
    ev = obj.evaluated_get(context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        if not mesh or len(mesh.vertices) < 2 or len(mesh.polygons):
            raise ValueError("Choose an unfilled curve with no bevel")
        coords = np.array([v.co[:] for v in mesh.vertices])
        coords -= (coords.max(axis=0) + coords.min(axis=0)) / 2
        extent = np.linalg.norm(coords, axis=1).max()
        if extent < 1e-7:
            raise ValueError("The curve has no extent")
        coords /= extent
        if np.ptp(coords[:, 2]) < 1e-6:
            coords = coords[:, [0, 2, 1]]
        samples = []
        for edge in mesh.edges:
            a, b = coords[list(edge.vertices)]
            steps = max(1, min(80, math.ceil(np.linalg.norm(b - a) * 20)))
            samples.extend(a + (b - a) * j / steps for j in range(steps))
            samples.append(b)
        samples = np.unique(np.round(samples, 5), axis=0)
        samples = samples[np.linalg.norm(samples, axis=1) > 1e-6]
        if not len(samples):
            raise ValueError("Curve needs connected points")
        return [
            [(p * (i / 12)).tolist() for i in range(13)]
            for p in samples[:: math.ceil(len(samples) / 220)]
        ]
    finally:
        ev.to_mesh_clear()


def read_json(filename):
    path = Path(bpy.path.abspath(filename))
    if not path.is_file() or path.stat().st_size > design.MAX_DOC:
        raise ValueError("Choose a JSON document up to 16 MiB")
    return json.loads(path.read_text("utf-8-sig"))


def populate(editor, layers):
    editor.layers.clear()
    for item in layers:
        dest = editor.layers.add()
        for field, value in item.items():
            if field == "paths":
                dest.geometry = json.dumps(value) if value else ""
            elif field in ("color", "end_color"):
                setattr(
                    dest, field, [int(value[i : i + 2], 16) / 255 for i in (1, 3, 5)]
                )
            else:
                setattr(dest, field, value)
    editor.index = 0


def definition(e):
    def rgb(c):
        return "#" + "".join(f"{round(x * 255):02x}" for x in c)

    layers = []
    for l in e.layers:
        geometry = (
            json.loads(l.geometry or "[]") if l.shape in ("Motion", "Curve") else []
        )
        layers.append(
            design.layer(
                l.shape,
                spread=l.spread,
                brightness=l.brightness,
                profile=l.profile,
                delay=l.delay,
                tail=l.tail,
                fade=l.fade,
                color=rgb(l.color),
                end_color=rgb(l.end_color),
                paths=geometry,
            )
        )
    return layers


def thumbnail(preview, layers, phase):
    """Project the active 3D paths into a small additive front-view preview."""
    pixels = np.zeros((128, 128, 4), np.float32)
    pixels[:] = (0.003, 0.007, 0.019, 1)
    for i, l in enumerate(layers):
        age = (phase - l["delay"]) / (1 - l["delay"])
        if age <= 0 or age >= 1:
            continue
        progress = (1 - (1 - age) ** 2.15) * (1 + l["tail"])
        lo, hi = max(0, progress - l["tail"]), min(1.0, progress)
        if lo >= hi:
            continue
        groups = {}
        for path in design.paths(l, i + 1):
            groups.setdefault(len(path), []).append(path)
        for length, paths in groups.items():
            a = np.asarray(paths)
            fractions = np.linspace(lo, hi, 20)
            pos = fractions * (length - 1)
            left = np.minimum(pos.astype(int), length - 2)
            xyz = (
                a[:, left] + (a[:, left + 1] - a[:, left]) * (pos - left)[None, :, None]
            )
            xy = xyz[:, :, [0, 2]] * l["spread"] * 45 / (1 + xyz[:, :, 1:2] * 0.09) + 64
            xy = np.clip(xy, 0, 127).astype(int)
            rgb = (
                np.array(
                    [
                        [int(c[k : k + 2], 16) / 255 for k in (1, 3, 5)]
                        for c in (l["color"], l["end_color"])
                    ]
                )
                ** 2.2
            )
            tint = rgb[0] + fractions[:, None] * (rgb[1] - rgb[0])
            power = (
                np.minimum(1, (1 - fractions) / l["fade"])
                * np.linspace(0.05, 1, 20) ** 1.8
            )
            power *= l.get("brightness", 1)
            if l.get("profile") == "Broken":
                power *= np.maximum(0.01, np.sin(fractions * 55)) ** 2
            if l["shape"] == "Glitter":
                power *= np.cos(fractions * 50) ** 4 * 2
            np.add.at(
                pixels, (xy[:, :, 1], xy[:, :, 0], slice(0, 3)), tint * power[:, None]
            )
    pixels[:, :, :3] += (
        sum(np.roll(pixels[:, :, :3], k, axis=a) for k in (-1, 1) for a in (0, 1))
        * 0.14
    )
    preview.image_size = (128, 128)
    preview.image_pixels_float = np.clip(pixels, 0, 1).ravel().tolist()


cache = {}


def update_icons(scene, icons, items):
    if icons is None or not scene or service.KEY not in scene:
        return
    e = scene.openpyro_editor
    data = scene[service.KEY]
    if cache.get("doc") != data or cache.get("scene") != scene.session_uid:
        effects = json.loads(data).get("effects", {})
        del items[len(model.KINDS) :]
        for i, (name, layers) in enumerate(effects.items()):
            key = f"custom{i}"
            icon = icons[key] if key in icons else icons.new(key)
            thumbnail(icon, layers, max(0.36, min(l["delay"] for l in layers) + 0.05))
            items.append(
                (name, name, "Custom visual effect", icon.icon_id, len(model.KINDS) + i)
            )
        cache.update(doc=data, scene=scene.session_uid)
    if not e.layers:
        return
    if e.play:
        e.phase = (e.phase + 0.035) % 1
    layers = definition(e)
    state = (layers, e.phase)
    if cache.get("state") == state:
        return
    icon = icons["draft"] if "draft" in icons else icons.new("draft")
    thumbnail(icon, layers, e.phase)
    cache["state"] = state
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def previews():
    from . import ui

    try:
        update_icons(bpy.context.scene, ui.icons, ui.effect_items)
    except (ValueError, RuntimeError, ReferenceError, AttributeError):
        return 0.4
    return (
        0.09 if bpy.context.scene and bpy.context.scene.openpyro_editor.play else 0.22
    )


def run(context, op, key):
    from . import ui

    scene = context.scene
    e = scene.openpyro_editor
    u = context.window_manager.openpyro_ui
    p = service.read(scene)
    if op == "new":
        populate(e, [design.layer()])
        e.name_input = "New effect"
    elif op == "trio":
        populate(
            e,
            [
                design.layer(),
                design.layer(
                    "Ring",
                    spread=0.56,
                    delay=0.06,
                    color="#58eaff",
                    end_color="#526eff",
                ),
                design.layer(
                    "Glitter",
                    delay=0.27,
                    spread=0.83,
                    tail=0.09,
                    color="#ffda80",
                    end_color="#ff9125",
                ),
            ],
        )
        e.name_input = "Aurora"
    elif op == "load":
        populate(e, p["effects"][key])
        e.name_input = key
    elif op == "layer":
        if len(e.layers) >= 8:
            raise ValueError("Maximum eight layers")
        e.layers.add()
        e.index = len(e.layers) - 1
    elif op == "pick":
        e.index = int(key)
    elif op == "drop":
        e.layers.remove(e.index)
        e.index = max(0, e.index - 1)
    elif op in ("capture", "motion"):
        layer = e.layers[e.index]
        data = (
            curve_paths(e.curve, context)
            if op == "capture"
            else design.motion(read_json(e.motion))
        )
        layer.geometry = json.dumps(data, separators=(",", ":"))
        layer.shape = "Curve" if op == "capture" else "Motion"
    elif op == "save":
        layers = definition(e)
        service.execute("save_effect", dict(name=e.name_input, layers=layers))
        update_icons(scene, ui.icons, ui.effect_items)
        u.kind = e.name_input
    elif op == "mark_select":
        f, label, _ = next(
            row
            for row in design.marker_rows(p, service.audio_end(scene))
            if row[2] == key
        )
        e.selected = key
        e.marker = label
        scene.frame_set(f)
    elif op in ("mark_add", "mark_move", "mark_delete"):
        if op != "mark_add" and not e.selected:
            raise ValueError("Select a marker or beat first")
        service.execute(
            "edit_marker",
            dict(
                key="" if op == "mark_add" else e.selected,
                frame=scene.frame_current,
                name=e.marker,
                remove=op == "mark_delete",
            ),
        )
        e.selected = ""
    elif op == "snap":
        active = scene.sequence_editor.active_strip
        if not active or not active.get("openpyro_id"):
            raise ValueError("Select a visual strip")
        service.execute(
            "snap_marker", dict(cue_id=active["openpyro_id"], key=e.selected)
        )
    elif op == "preview":
        e.proposal = ""
        doc = read_json(e.timeline)
        proposed = service.execute("preview_rehearsal", {"document": doc})
        e.proposal = json.dumps(
            {"document": doc, "preview": proposed, "basis": fingerprint(p)}
        )
        e.page = 1
    elif op == "apply":
        plan = json.loads(e.proposal)
        if plan["basis"] != fingerprint(p):
            raise ValueError("The show changed. Preview the timeline again")
        service.execute("apply_rehearsal", {"document": plan["document"]})
        e.proposal = ""
    elif op == "compare":
        old = review.read_archive(bpy.path.abspath(e.earlier))
        new = review.read_archive(bpy.path.abspath(e.later)) if e.later else p
        dest = service.fresh("Changes", ".html")
        dest.write_text(review.changes(old, new, e.revision), encoding="utf8")
        return str(dest)
    elif op == "review":
        previous = bpy.path.abspath(e.earlier) if e.earlier else None
        cleared = e.cleared
        e.cleared = False
        return service.execute(
            "export_review",
            dict(label=e.revision, previous=previous, include_audio=cleared),
        )["path"]
    else:
        raise ValueError("Unknown editor command")


def fingerprint(p):
    import hashlib

    return hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()


class Edit(bpy.types.Operator):
    bl_idname = "openpyro.edit"
    bl_label = "Edit visual show"
    op: StringProperty()
    key: StringProperty()

    def execute(self, context):
        e = context.scene.openpyro_editor
        try:
            path = run(context, self.op, self.key)
            if path:
                e.notice = Path(path).name
                self.report({"INFO"}, path)
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


def action(layout, op, label, key="", *, selected=False):
    button = layout.operator("openpyro.edit", text=label, depress=selected)
    button.op = op
    button.key = key


class Section:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "OpenPyro"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return service.KEY in context.scene


class DesignerPanel(Section, bpy.types.Panel):
    bl_label = "Visual Firework Designer"
    bl_idname = "VIEW3D_PT_openpyro_designer"

    def draw(self, context):
        from . import ui

        l = self.layout
        e = context.scene.openpyro_editor
        row = l.row(align=True)
        action(row, "new", "New effect")
        action(row, "trio", "Layered preset")
        if e.layers:
            l.prop(e, "name_input")
            if ui.icons is not None and "draft" in ui.icons:
                l.template_icon(icon_value=ui.icons["draft"].icon_id, scale=6)
            row = l.row()
            row.prop(e, "phase")
            row.prop(e, "play", text="", icon="PAUSE" if e.play else "PLAY")
            for i, entry in enumerate(e.layers):
                action(
                    l,
                    "pick",
                    f"{i + 1}  {entry.shape}",
                    str(i),
                    selected=i == e.index,
                )
            row = l.row(align=True)
            action(row, "layer", "Add layer")
            action(row, "drop", "Remove")
            b = l.box()
            entry = e.layers[e.index]
            b.prop(entry, "shape")
            if entry.shape == "Curve":
                b.prop(e, "curve")
                action(b, "capture", "Capture curve")
            if entry.shape == "Motion":
                b.prop(e, "motion")
                action(b, "motion", "Import XYZ")
            for field in (
                "spread",
                "brightness",
                "profile",
                "tail",
                "fade",
                "delay",
                "color",
                "end_color",
            ):
                b.prop(entry, field)
            action(
                l,
                "save",
                "Update named effect"
                if e.name_input
                in json.loads(context.scene[service.KEY]).get("effects", {})
                else "Save to show library",
            )
        for name in json.loads(context.scene[service.KEY]).get("effects", {}):
            action(l, "load", "Edit · " + name, name)


class TimingPanel(Section, bpy.types.Panel):
    bl_label = "Music timing"
    bl_idname = "VIEW3D_PT_openpyro_timing"

    def draw(self, context):
        scene = context.scene
        e = scene.openpyro_editor
        l = self.layout
        l.prop(e, "marker")
        action(l, "mark_add", "Add at playhead")
        row = l.row(align=True)
        action(row, "mark_move", "Move / rename")
        action(row, "mark_delete", "Remove")
        action(l, "snap", "Snap active cue to marker")
        p = json.loads(scene[service.KEY])
        p.setdefault("markers", [])
        rows = [
            r
            for r in design.marker_rows(p, service.audio_end(scene) or 0)
            if "/" not in r[2] or r[2].startswith("beats/")
        ]
        for frame, name, key in paginate(l, e, rows, "marker_page"):
            action(
                l,
                "mark_select",
                f"{frame:05d}  {name}",
                key,
                selected=key == e.selected,
            )


def paginate(layout, e, rows, field):
    pages = max(1, (len(rows) + 9) // 10)
    page = min(getattr(e, field), pages)
    if pages > 1 or getattr(e, field) > 1:
        layout.prop(e, field, text=f"Page (1–{pages})")
    return rows[(page - 1) * 10 : page * 10]


class ReviewPanel(Section, bpy.types.Panel):
    bl_label = "Rehearsal & show review"
    bl_idname = "VIEW3D_PT_openpyro_review"

    def draw(self, context):
        e = context.scene.openpyro_editor
        l = self.layout
        l.prop(e, "timeline")
        action(l, "preview", "Preview visual timeline")
        if e.proposal:
            preview = json.loads(e.proposal)["preview"]
            known, unknown = preview["cues"], preview["unknown"]
            l.label(text=f"{len(known)} additions · {len(unknown)} unknown")
            rows = [(f, "Unknown · " + name) for f, name in unknown] + [
                (c["start"], f"{c['kind']} · T{c['track']} · {c['duration']} f")
                for c in known
            ]
            for frame, name in paginate(l, e, rows, "page"):
                l.label(text=f"{frame}  {name}")
            if known:
                action(l, "apply", "Apply recognized cues")
        b = l.box()
        b.prop(e, "earlier")
        b.prop(e, "later")
        action(b, "compare", "Compare revisions")
        l.prop(e, "revision")
        l.prop(e, "cleared")
        action(l, "review", "Export for Show Review")
        if e.notice:
            l.label(text=e.notice)
        from .ui import button

        button(l, "exchange", "Open exchange folder")


classes = (Layer, Editor, Edit, DesignerPanel, TimingPanel, ReviewPanel)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.openpyro_editor = PointerProperty(type=Editor)
    bpy.app.timers.register(previews, first_interval=0.1, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(previews):
        bpy.app.timers.unregister(previews)
    cache.clear()
    del bpy.types.Scene.openpyro_editor
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
