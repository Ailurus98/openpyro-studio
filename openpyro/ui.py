"""Artist-facing sidebar. All committed edits pass through service.execute."""

import json
import shutil
from pathlib import Path
import bpy.utils.previews
import bpy
from bpy.props import (
    StringProperty,
    EnumProperty,
    IntProperty,
    FloatProperty,
    FloatVectorProperty,
    PointerProperty,
    BoolProperty,
)
from . import model, service, bridge, compat, festival, design, simulation


def choices(values):
    return [(s, s, "") for s in values]


icons = None
effect_items = []


def effect_choices(self, context):
    return effect_items


def effect_defaults(u, context):
    if u.kind in model.FLAMES:
        if not u.get("flame_selected"):
            u["last_center"] = list(u.pos)
            u["last_duration"] = u.duration
            u["last_color"] = list(u.color)
            u["last_end_color"] = list(u.end_color)
            u.pos = (0, -1.95, 0)
        u["flame_selected"] = True
        u.duration = 14 if u.kind == "Flame Burst" else 60
        u.color = (1, 0.21, 0.015)
        u.end_color = (1, 0.68, 0.09)
    elif u.get("flame_selected"):
        u["flame_selected"] = False
        u.pos = u["last_center"]
        u.duration = u["last_duration"]
        u.color = u["last_color"]
        u.end_color = u["last_end_color"]


class StudioSettings(bpy.types.PropertyGroup):
    width: FloatProperty(name="Width", default=0.85, min=0.05, max=12)
    stage_source: PointerProperty(name="Stage collection", type=bpy.types.Collection)
    show_camera: PointerProperty(
        name="Show camera",
        type=bpy.types.Object,
        poll=lambda self, obj: obj.type == "CAMERA",
    )
    name_input: StringProperty(name="Show name", default="Evening study", maxlen=80)
    kind: EnumProperty(name="Effect", items=effect_choices, update=effect_defaults)
    duration: IntProperty(name="Frames", default=56, min=4, max=1200)
    track: IntProperty(name="Track", default=1, min=1, max=model.optics.TRACKS)
    size: FloatProperty(name="Radius", default=4, min=0.1, max=30)
    pos: FloatVectorProperty(
        name="Center", subtype="XYZ", default=(0, 0, 6), min=-100, max=100
    )
    color: FloatVectorProperty(
        name="Start color", subtype="COLOR_GAMMA", default=(1, 0.60, 0.44), min=0, max=1
    )
    end_color: FloatVectorProperty(
        name="End color", subtype="COLOR_GAMMA", default=(1, 0.84, 0.51), min=0, max=1
    )
    gravity: FloatProperty(name="Gravity", default=1, min=0, max=3)
    drag: FloatProperty(name="Air drag", default=1, min=0.1, max=3)
    ember_life: FloatProperty(name="Ember lifetime", default=1, min=0.2, max=1.5)
    seed: IntProperty(name="Variation", default=1, min=0)
    group: StringProperty(name="Group", default="Main", maxlen=80)
    search: StringProperty(name="Find cues", options={"TEXTEDIT_UPDATE"})
    camera: EnumProperty(name="Camera", items=choices(model.CAMERAS))
    environment: EnumProperty(name="Sky", items=choices(("Night", "Dusk", "Day")))
    smoke_density: FloatProperty(name="Smoke density", default=0.75, min=0, max=2)
    smoke_drift: FloatProperty(name="Smoke drift", default=0.45, min=-2, max=2)
    exposure: FloatProperty(name="Exposure (EV)", default=-0.45, min=-3, max=3)
    glow: FloatProperty(name="Bloom strength", default=0.22, min=0, max=1)
    shutter: FloatProperty(name="Motion blur shutter", default=0, min=0, max=1)
    wind: FloatProperty(name="Trail drift", default=0, min=-1, max=1)
    smoke: BoolProperty(name="Cinema smoke", default=True)
    view_mode: EnumProperty(name="View", items=choices(model.optics.MODES))
    quality: EnumProperty(name="Quality", items=choices(("Preview", "Cinema")))


for key, (label, default, low, high) in model.optics.CONTROLS.items():
    StudioSettings.__annotations__[key] = FloatProperty(
        name=label, default=float(default), min=float(low), max=float(high)
    )


def settings_dict(u):
    def hex_color(rgb):
        return "#" + "".join(f"{round(v * 255):02x}" for v in rgb)

    return dict(
        kind=u.kind,
        duration=u.duration,
        track=u.track,
        x=u.pos[0],
        y=u.pos[1],
        z=u.pos[2],
        color=hex_color(u.color),
        end_color=hex_color(u.end_color),
        group=u.group,
        size=u.size,
        width=u.width,
        seed=u.seed,
        **{k: getattr(u, k) for k in model.MOTION},
    )


class StudioAction(bpy.types.Operator):
    bl_idname = "openpyro.action"
    bl_label = "Studio action"
    op: StringProperty()
    uid: StringProperty()

    def invoke(self, context, event):
        if self.op == "remove_visual_effect":
            return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)

    def execute(self, context):
        u, sc = context.window_manager.openpyro_ui, context.scene
        op = self.op
        try:
            if op == "stage_view":
                if self.uid == "Camera" and u.show_camera:
                    if u.show_camera.name not in sc.objects:
                        raise ValueError("Select a camera in this show")
                    sc["openpyro_return_camera"] = u.show_camera
                festival.activate(sc, self.uid)
                if context.area and context.area.type == "VIEW_3D":
                    context.space_data.camera = sc.camera
                    context.space_data.region_3d.view_perspective = "CAMERA"
                return {"FINISHED"}
            if op == "stage_set":
                if self.uid == "custom" and not u.stage_source:
                    raise ValueError("Select a collection first")
                festival.choose_set(
                    sc, u.stage_source if self.uid == "custom" else None
                )
                return {"FINISHED"}
            if op == "present":
                space = context.space_data
                space.region_3d.view_perspective = "CAMERA"
                space.overlay.show_overlays = False
                space.shading.type = "RENDERED"
                bpy.ops.screen.screen_full_area(use_hide_panels=True)
                return {"FINISHED"}
            if op == "audition":
                active = sc.sequence_editor.active_strip
                if not active:
                    raise ValueError("Select a cue to preview")
                sc.frame_set(compat.start(active))
                if not context.screen.is_animation_playing:
                    bpy.ops.screen.animation_play()
                return {"FINISHED"}
            if op == "workspace":
                create_workspace(context)
                return {"FINISHED"}
            if op == "bridge":
                if bridge.folder:
                    bridge.stop()
                else:
                    context.window_manager.clipboard = bridge.start()
                    self.report({"INFO"}, "MCP session folder copied")
                return {"FINISHED"}
            if op == "copy":
                context.window_manager.clipboard = str(bridge.folder)
                return {"FINISHED"}
            if op == "approve":
                bridge.approve()
                return {"FINISHED"}
            if op == "exchange":
                bpy.ops.wm.path_open(filepath=str(service.exchange()))
                return {"FINISHED"}
            args = {}
            if op == "export_collection":
                ids = [
                    s["openpyro_id"] for s in service.strips(sc).values() if s.select
                ]
                args = dict(name=u.group, cue_ids=ids)
            elif op == "create_project":
                args["name"] = u.name_input
            elif op == "add_visual_effect":
                args = dict(settings_dict(u), start=sc.frame_current)
            elif op in (
                "select",
                "modify_visual_effect",
                "duplicate",
                "remove_visual_effect",
                "apply_group",
            ):
                p = service.read(sc)
                active = sc.sequence_editor.active_strip
                uid = self.uid or (active.get("openpyro_id") if active else None)
                c = next((c for c in p["cues"] if c["id"] == uid), None)
                if not c:
                    raise ValueError("Select a cue from the list or Sequencer")
                if op == "select":
                    strip = service.strips(sc)[uid]
                    for s in sc.sequence_editor.strips:
                        s.select = s == strip
                    sc.sequence_editor.active_strip = strip
                    sc.frame_set(c["start"])
                    for field in (
                        "kind",
                        "size",
                        "width",
                        "track",
                        "seed",
                        *model.MOTION,
                        "duration",
                        "group",
                    ):
                        setattr(u, field, c[field])
                    u.pos = (c["x"], c["y"], c["z"])
                    for field in ("color", "end_color"):
                        setattr(
                            u,
                            field,
                            [int(c[field][i : i + 2], 16) / 255 for i in (1, 3, 5)],
                        )
                    return {"FINISHED"}
                if op == "duplicate":
                    op, args = (
                        "edit_visual_sequence",
                        dict(cue_ids=[uid], changes={}, duplicate=True),
                    )
                elif op == "apply_group":
                    op, args = (
                        "edit_visual_sequence",
                        dict(
                            cue_ids=[
                                v["id"] for v in p["cues"] if v["group"] == c["group"]
                            ],
                            changes={
                                "color": settings_dict(u)["color"],
                                "end_color": settings_dict(u)["end_color"],
                            },
                        ),
                    )
                elif op == "remove_visual_effect":
                    args = dict(cue_id=uid, confirm=True)
                else:
                    args = dict(cue_id=uid, changes=settings_dict(u))
            elif op == "configure_camera":
                args["camera"] = u.camera
            elif op == "configure_environment":
                args.update(
                    environment=u.environment,
                    wind=u.wind,
                    smoke=u.smoke,
                    **{
                        k: getattr(u, k)
                        for k in [
                            "smoke_density",
                            "smoke_drift",
                            "exposure",
                            "glow",
                            "shutter",
                            *model.optics.DEFAULTS,
                        ]
                    },
                )
            elif op == "configure_quality":
                args["quality"] = u.quality
            result = service.execute(op, args)
            if op == "add_visual_effect":
                sc.sequence_editor.active_strip = service.strips(sc)[
                    result["cues"][-1]["id"]
                ]
            if "path" in result:
                self.report({"INFO"}, result["path"])
            return {"FINISHED"}
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}


class StudioFile(bpy.types.Operator):
    bl_idname = "openpyro.file"
    bl_label = "Import into Studio"
    filepath: StringProperty(subtype="FILE_PATH")
    kind: EnumProperty(items=choices(("Audio", "Project", "Collection")))
    filter_glob: StringProperty(options={"HIDDEN"})

    def invoke(self, context, event):
        self.filter_glob = {
            "Project": "*.opyro",
            "Collection": "*.opreset",
            "Audio": "*.wav;*.flac;*.ogg;*.mp3",
        }[self.kind]
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            path = Path(self.filepath)
            valid = {
                "Project": {".opyro"},
                "Collection": {".opreset"},
                "Audio": {".wav", ".mp3", ".ogg", ".flac"},
            }[self.kind]
            if (
                path.suffix.lower() not in valid
                or path.stat().st_size > service.MAX_AUDIO + design.MAX_DOC
            ):
                raise ValueError("Unsupported type or file too large")
            dest = service.fresh(self.kind, path.suffix.lower())
            shutil.copyfile(path, dest)
            if self.kind == "Collection":
                service.execute(
                    "place_collection",
                    dict(
                        filename=dest.name,
                        start=context.scene.frame_current,
                        track=context.window_manager.openpyro_ui.track,
                    ),
                )
            else:
                service.execute(
                    "load_project" if self.kind == "Project" else "import_audio",
                    {"filename": dest.name},
                )
            return {"FINISHED"}
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}


class DropCollection(bpy.types.Operator):
    bl_idname = "openpyro.drop_collection"
    bl_label = "Place visual collection"
    filepath: StringProperty(subtype="FILE_PATH")

    def invoke(self, context, event):
        try:
            frame, channel = context.region.view2d.region_to_view(
                event.mouse_region_x, event.mouse_region_y
            )
            src = Path(self.filepath)
            if src.suffix.lower() != ".opreset" or src.stat().st_size > 2097152:
                raise ValueError("Choose a Studio .opreset collection")
            dest = service.fresh("Collection", ".opreset")
            shutil.copyfile(src, dest)
            service.execute(
                "place_collection",
                dict(
                    filename=dest.name,
                    start=max(1, round(frame)),
                    track=max(1, min(model.optics.TRACKS, int(channel) - 1)),
                ),
            )
            return {"FINISHED"}
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}


class PlaceAsset(bpy.types.Operator):
    bl_idname = "openpyro.place_asset"
    bl_label = "Place OpenPyro cue at playhead"

    def execute(self, context):
        try:
            kind = next(
                tag.name.split("/", 1)[1]
                for tag in context.asset.metadata.tags
                if tag.name.startswith("OpenPyro/")
                and tag.name.split("/", 1)[1] in model.KINDS
            )
            u = context.window_manager.openpyro_ui
            u.kind = kind
            service.execute(
                "add_visual_effect",
                dict(settings_dict(u), kind=kind, start=context.scene.frame_current),
            )
            return {"FINISHED"}
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}


def asset_menu(self, context):
    asset = getattr(context, "asset", None)
    if (
        asset
        and service.KEY in context.scene
        and any(t.name.startswith("OpenPyro/") for t in asset.metadata.tags)
    ):
        self.layout.operator("openpyro.place_asset")


class CollectionHandler(bpy.types.FileHandler):
    bl_idname = "OPENPYRO_FH_collection"
    bl_label = "OpenPyro visual collection"
    bl_import_operator = "openpyro.drop_collection"
    bl_file_extensions = ".opreset"

    @classmethod
    def poll_drop(cls, context):
        return (
            context.area
            and context.area.type == "SEQUENCE_EDITOR"
            and service.KEY in context.scene
        )


def create_workspace(context):
    win = context.window
    existing = next(
        (w for w in bpy.data.workspaces if w.get("openpyro_workspace")), None
    )
    if existing:
        win.workspace = existing
        return
    original = win.workspace
    bpy.ops.workspace.duplicate()

    def finish():
        if win.workspace == original:
            return None
        win.workspace.name = "OpenPyro Fireworks Studio"
        win.workspace["openpyro_workspace"] = True

        for area in win.screen.areas:
            if area.type == "DOPESHEET_EDITOR":
                area.type = "SEQUENCE_EDITOR"
                area.spaces.active.view_type = "SEQUENCER"
            elif area.type == "VIEW_3D":
                space = area.spaces.active
                space.show_region_ui = True
                space.region_3d.view_perspective = "CAMERA"
                space.overlay.show_overlays = False
                space.shading.color_type = "MATERIAL"

        return None

    bpy.app.timers.register(finish, first_interval=0.25)


def button(layout, op, label, uid=""):
    b = layout.operator("openpyro.action", text=label)
    b.op, b.uid = op, uid


class StudioPanel(bpy.types.Panel):
    bl_label = "OpenPyro Fireworks Studio"
    bl_idname = "VIEW3D_PT_openpyro_studio"
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "OpenPyro"

    def draw(self, context):
        l, u, sc = self.layout, context.window_manager.openpyro_ui, context.scene
        l.use_property_split = True
        if service.KEY not in sc:
            l.prop(u, "name_input")
            button(l, "create_project", "Create show")
            l.operator("openpyro.file", text="Open show").kind = "Project"
        else:
            p = json.loads(sc[service.KEY])
            l.label(text=p["name"], icon="SCENE_DATA")
            button(l, "workspace", "Open studio workspace")
            if p["camera"] == "Stage View":
                b = l.box()
                b.label(text="Stage View", icon="CAMERA_DATA")
                b.prop(u, "stage_source")
                row = b.row(align=True)
                button(row, "stage_set", "Use collection", "custom")
                button(row, "stage_set", "Starter stage", "starter")
                b.prop(u, "show_camera")
                grid = b.grid_flow(columns=2, align=True)
                for name in (*festival.VIEWS, "Camera"):
                    button(grid, "stage_view", name, name)
            b = l.box()
            b.label(text="Cue at frame " + str(sc.frame_current))
            b.template_icon_view(u, "kind", show_labels=True, scale=3.5)
            for prop in (
                "kind",
                "duration",
                "track",
                "group",
                "pos",
                "size",
                "seed",
                "color",
                "end_color",
            ):
                if prop == "size" and u.kind in model.FLAMES:
                    b.prop(u, "size", text="Height")
                    b.prop(u, "width")
                elif prop == "pos" and u.kind in model.FLAMES:
                    b.prop(u, "pos", text="Base")
                else:
                    b.prop(u, prop)
            if u.kind in model.PRESETS or u.kind in simulation.PROFILES:
                for key in model.MOTION:
                    b.prop(u, key)
            button(b, "add_visual_effect", "Add at playhead")
            row = b.row(align=True)
            button(row, "modify_visual_effect", "Apply to cue")
            button(row, "duplicate", "Duplicate")
            button(b, "apply_group", "Apply colors to group")
            row = b.row(align=True)
            button(row, "export_collection", "Save selection")
            row.operator("openpyro.file", text="Place collection").kind = "Collection"
            button(b, "audition", "Play from selected cue")
            b = l.box()
            b.prop(u, "search", icon="VIEWZOOM")
            entries = [
                c
                for c in p["cues"]
                if u.search.casefold() in (c["kind"] + " " + c["group"]).casefold()
            ]
            times = service.strips(sc)
            for c in sorted(
                entries,
                key=lambda v: compat.start(times[v["id"]]) if v["id"] in times else 0,
            )[:16]:
                s = times.get(c["id"])
                if s:
                    button(
                        b,
                        "select",
                        f"{compat.start(s):04d}   {c['kind']}   /   {c['group']}",
                        c["id"],
                    )
            if len(entries) > 16:
                b.label(text="Showing first 16 matches")
            row = b.row(align=True)
            for action, label in (
                ("undo_operation", "Undo"),
                ("redo_operation", "Redo"),
                ("remove_visual_effect", "Remove"),
            ):
                button(row, action, label)
            b = l.box()
            b.label(text=p["audio"] or "Soundtrack")
            b.operator("openpyro.file", text="Import audio").kind = "Audio"
            row = b.row(align=True)
            button(row, "analyze_music", "Analyze")
            button(row, "generate_virtual_choreography", "Add beat cues")
            if p["analysis"]:
                b.label(
                    text=f"{p['analysis']['bpm']:g} BPM   •   {len(p['analysis']['beats'])} beats"
                )
            b = l.box()
            b.label(text="Atmosphere and camera")
            b.prop(u, "view_mode", expand=True)
            b.label(text="Motion and smoke")
            for prop in (
                "irregularity",
                "wind",
                "turbulence",
                "smoke",
                "smoke_density",
                "smoke_drift",
                "afterglow",
            ):
                b.prop(u, prop)
            if u.view_mode == "Photographic":
                b.prop(u,"ember_density")
                b.label(text="Sky and distance")
                for prop in (
                    "humidity",
                    "aerosol",
                    "sky_glow",
                    "visibility",
                    "cloud_cover",
                ):
                    b.prop(u, prop)
            b.label(text="Lens and exposure")
            for prop in ("exposure", "glow", "shutter"):
                b.prop(u, prop)
            if u.view_mode == "Photographic":
                for prop in (
                    "lens_mm",
                    "iso",
                    "latitude",
                    "highlight_color",
                    "grain",
                    "halation",
                    "diffraction",
                ):
                    b.prop(u, prop)
            b.prop(u, "environment")
            button(b, "configure_environment", "Apply atmosphere and lens")
            for prop in ("camera", "quality"):
                row = b.row(align=True)
                row.prop(u, prop)
                button(row, "configure_" + prop, "Apply")
            row = b.row(align=True)
            button(row, "render_preview", "Render still")
            button(row, "export_video", "Export video")
            button(b, "export_storyboard", "Export storyboard")
            button(b, "export_cue_sheet", "Export cue sheet")
            button(b, "present", "Present in camera view")
            row = l.row(align=True)
            button(row, "save_project", "Save archive")
            row.operator("openpyro.file", text="Open archive").kind = "Project"
            row = l.row(align=True)
            row.prop(u, "name_input", text="")
            button(row, "create_project", "New show")
        button(l, "exchange", "Open exchange folder")
        button(l, "bridge", "Disconnect MCP" if bridge.folder else "Connect MCP")
        if bridge.folder:
            button(l, "copy", "Copy session path")
        if bridge.pending:
            l.label(text=bridge.pending[0][0].replace("_", " ").title())
            edit = json.loads(bridge.pending[0][1])
            if "cue_id" in edit:
                l.label(text="Cue " + edit["cue_id"][:12])
            button(l, "approve", "Authorize this MCP edit")


classes = (
    StudioSettings,
    StudioAction,
    StudioFile,
    DropCollection,
    PlaceAsset,
    CollectionHandler,
    StudioPanel,
)


def register():
    global icons
    icons = bpy.utils.previews.new()
    for i, name in enumerate(model.KINDS):
        file = Path(__file__).parent / "thumbnails" / (name + ".png")
        icon = icons.load(name, str(file), "IMAGE").icon_id if file.is_file() else 0
        effect_items.append((name, name, name + " visual cue", icon, i))
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.openpyro_ui = PointerProperty(type=StudioSettings)
    bpy.types.ASSETBROWSER_MT_context_menu.append(asset_menu)


def unregister():
    global icons
    bpy.types.ASSETBROWSER_MT_context_menu.remove(asset_menu)
    bpy.utils.previews.remove(icons)
    icons = None
    effect_items.clear()
    del bpy.types.WindowManager.openpyro_ui
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
