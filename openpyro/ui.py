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


def reset_page(u, context):
    u.cue_page = 0


class StudioSettings(bpy.types.PropertyGroup):
    section: EnumProperty(
        name="Studio",
        items=[
            ("CUES", "Cues", "Browse, place and edit effects"),
            ("SCENE", "Scene", "Stage, camera, atmosphere and lens"),
            ("OUTPUT", "Output", "Render quality, previews and exports"),
            ("SHOW", "Show", "Files, soundtrack, workspace and MCP"),
        ],
        options={"SKIP_SAVE"},
    )
    cue_page: IntProperty(default=0, min=0, options={"SKIP_SAVE"})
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
    search: StringProperty(name="Find cues", update=reset_page, options={"TEXTEDIT_UPDATE"})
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
            if op == "cue_page":
                u.cue_page = max(0, int(self.uid))
                return {"FINISHED"}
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
            if op == "create_project":
                u.section, u.search, u.cue_page = "CUES", "", 0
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
                if self.kind == "Project":
                    u = context.window_manager.openpyro_ui
                    u.section, u.search, u.cue_page = "CUES", "", 0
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


def button(layout, op, label, uid="", *, icon="NONE", selected=False, enabled=True):
    target = layout if enabled else layout.row(align=True)
    if not enabled:
        target.enabled = False
    b = target.operator("openpyro.action", text=label, icon=icon, depress=selected)
    b.op, b.uid = op, uid


def fold(layout, key, title, closed=True):
    header, body = layout.panel("openpyro_" + key, default_closed=closed)
    header.label(text=title)
    return body


def cue_browser(layout, u, project, times, active):
    layout.prop(u, "search", text="", icon="VIEWZOOM", placeholder="Find effect or group")
    query = u.search.strip().casefold()
    entries = sorted(
        (c for c in project["cues"] if c["id"] in times
         and query in (c["kind"] + " " + c["group"]).casefold()),
        key=lambda c: compat.start(times[c["id"]]),
    )
    if not entries:
        layout.label(text="No matches" if query else "No cues yet", icon="INFO")
        return
    size = 4
    last = (len(entries) - 1) // size
    page = min(u.cue_page, last)
    column = layout.column(align=True)
    for cue in entries[page * size : (page + 1) * size]:
        uid = cue["id"]
        label = f"{compat.start(times[uid]):04d}  {cue['kind']} / {cue['group']}"
        button(column, "select", label, uid, selected=uid == active,
               icon="RADIOBUT_ON" if uid == active else "RADIOBUT_OFF")
    if last:
        row = layout.row(align=True)
        button(row, "cue_page", "", str(page - 1), icon="TRIA_LEFT", enabled=page > 0)
        counter = row.row()
        counter.alignment = "CENTER"
        counter.label(text=f"Page {page + 1} of {last + 1}")
        button(row, "cue_page", "", str(page + 1), icon="TRIA_RIGHT", enabled=page < last)


def draw_cues(layout, u, scene, project, narrow):
    editor = scene.sequence_editor
    times = service.strips(scene) if editor else {}
    strip = editor.active_strip if editor else None
    active = strip.get("openpyro_id") if strip else None
    cue = next((c for c in project["cues"] if c["id"] == active), None)
    browser = fold(layout, "list", f"Cue list ({len(project['cues'])})", False)
    if browser is not None:
        cue_browser(browser, u, project, times, active)
    layout.label(text=f"Frame {scene.frame_current}", icon="TIME")
    picker = layout.column() if narrow else layout.row(align=True)
    picker.template_icon_view(u, "kind", show_labels=True, scale=2.5)
    picker.prop(u, "kind", text="")
    actions = layout.column() if narrow else layout.row(align=True)
    button(actions, "add_visual_effect", "Add at playhead", icon="ADD")
    button(actions, "modify_visual_effect", "Apply to cue", icon="CHECKMARK", enabled=bool(cue))
    if cue:
        layout.label(text=f"Selected: {cue['kind']} / {cue['group']}", icon="RESTRICT_SELECT_OFF")
    else:
        layout.label(text="Select a cue to edit", icon="INFO")
    for key in ("duration", "track", "group"):
        layout.prop(u, key)
    if u.kind in model.FLAMES:
        layout.prop(u, "pos", text="Base")
        layout.prop(u, "size", text="Height")
        layout.prop(u, "width")
    else:
        layout.prop(u, "pos")
        layout.prop(u, "size")
    layout.prop(u, "color")
    layout.prop(u, "end_color")
    motion = fold(layout, "motion", "Variation and motion")
    if motion is not None:
        motion.prop(u, "seed")
        if u.kind in model.PRESETS or u.kind in simulation.PROFILES:
            for key in model.MOTION:
                motion.prop(u, key)
    row = layout.column() if narrow else layout.row(align=True)
    button(row, "audition", "Play cue", icon="PLAY", enabled=bool(cue))
    button(row, "duplicate", "Duplicate", enabled=bool(cue))
    row = layout.row(align=True)
    button(row, "undo_operation", "Undo", icon="LOOP_BACK")
    button(row, "redo_operation", "Redo", icon="LOOP_FORWARDS")
    button(layout, "remove_visual_effect", "Remove cue", icon="TRASH", enabled=bool(cue))
    group = fold(layout, "groups", "Groups and collections")
    if group is not None:
        button(group, "apply_group", "Apply colors to group", enabled=bool(cue))
        button(group, "export_collection", "Save selection",
               enabled=any(s.select for s in times.values()))
        group.operator("openpyro.file", text="Place collection").kind = "Collection"


def draw_scene(layout, u, project, narrow):
    layout.prop(u, "camera")
    button(layout, "configure_camera", "Apply camera")
    if project["camera"] == "Stage View":
        stage = fold(layout, "stage", "Stage View", False)
        if stage is not None:
            stage.prop(u, "stage_source")
            button(stage, "stage_set", "Use collection", "custom", enabled=bool(u.stage_source))
            button(stage, "stage_set", "Starter stage", "starter")
            stage.prop(u, "show_camera")
            grid = stage.grid_flow(columns=1 if narrow else 2, align=True)
            for name in (*festival.VIEWS, "Camera"):
                button(grid, "stage_view", name, name)
    layout.prop(u, "view_mode", expand=not narrow)
    layout.prop(u, "environment")
    photo = u.view_mode == "Photographic"
    motion = fold(layout, "air", "Motion and smoke", False)
    if motion is not None:
        for key in ("irregularity", "wind", "turbulence", "smoke"):
            motion.prop(u, key)
        smoke = motion.column()
        smoke.enabled = u.smoke
        for key in ("smoke_density", "smoke_drift", "afterglow"):
            smoke.prop(u, key)
        if photo:
            motion.prop(u, "ember_density")
    if photo:
        sky = fold(layout, "sky", "Sky and distance")
        if sky is not None:
            for key in ("humidity", "aerosol", "sky_glow", "visibility", "cloud_cover"):
                sky.prop(u, key)
    lens = fold(layout, "lens", "Lens and exposure", False)
    if lens is not None:
        for key in ("exposure", "glow", "shutter"):
            lens.prop(u, key)
        if photo:
            for key in ("lens_mm", "iso", "latitude", "highlight_color",
                        "grain", "halation", "diffraction"):
                lens.prop(u, key)
    button(layout, "configure_environment", "Apply atmosphere and lens", icon="CHECKMARK")


def draw_output(layout, u):
    layout.prop(u, "quality")
    button(layout, "configure_quality", "Apply quality")
    layout.separator()
    button(layout, "render_preview", "Render still", icon="RENDER_STILL")
    button(layout, "export_video", "Export video", icon="RENDER_ANIMATION")
    button(layout, "present", "Present in camera view", icon="CAMERA_DATA")
    layout.separator()
    button(layout, "export_storyboard", "Export storyboard")
    button(layout, "export_cue_sheet", "Export cue sheet")
    button(layout, "exchange", "Open exchange folder", icon="FILE_FOLDER")


def draw_show(layout, u, project):
    if project:
        button(layout, "save_project", "Save archive", icon="FILE_TICK")
        button(layout, "workspace", "Open studio workspace")
        music = fold(layout, "music", "Soundtrack", False)
        if music is not None:
            if project["audio"]:
                music.label(text=project["audio"], icon="SOUND")
            music.operator("openpyro.file", text="Import audio").kind = "Audio"
            button(music, "analyze_music", "Analyze", enabled=bool(project["audio"]))
            analysis = project["analysis"]
            beats = (analysis or {}).get("beats", [])
            if analysis:
                music.label(text=f"{analysis['bpm']:g} BPM / {len(beats)} beats")
            manual = any(m.get("beat") for m in project.get("markers", []))
            button(music, "generate_virtual_choreography", "Add beat cues",
                   enabled=bool(project["audio"] and (beats or manual)))
    if project:
        layout.separator()
    layout.operator("openpyro.file", text="Open show", icon="FILE_FOLDER").kind = "Project"
    layout.prop(u, "name_input", text="Name")
    button(layout, "create_project", "New show" if project else "Create show", icon="ADD")
    button(layout, "exchange", "Open exchange folder", icon="FILE_FOLDER")
    layout.separator()
    button(layout, "bridge", "Disconnect MCP" if bridge.folder else "Connect MCP")
    if bridge.folder:
        button(layout, "copy", "Copy session path")


class StudioPanel(bpy.types.Panel):
    bl_label = "OpenPyro Studio"
    bl_idname = "VIEW3D_PT_openpyro_studio"
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "OpenPyro"

    def draw(self, context):
        layout, u, sc = self.layout, context.window_manager.openpyro_ui, context.scene
        narrow = context.region.width < 245 * context.preferences.system.ui_scale
        layout.use_property_split = context.region.width >= 440 * context.preferences.system.ui_scale
        layout.use_property_decorate = False
        if bridge.pending:
            box = layout.box()
            box.label(text=bridge.pending[0][0].replace("_", " ").title(), icon="INFO")
            edit = json.loads(bridge.pending[0][1])
            if "cue_id" in edit:
                box.label(text="Cue " + edit["cue_id"][:12])
            button(box, "approve", "Authorize this MCP edit")
        if service.KEY not in sc:
            draw_show(layout, u, None)
            return
        project = json.loads(sc[service.KEY])
        layout.label(text=project["name"], icon="SCENE_DATA")
        tabs = layout.row(align=True)
        tabs.use_property_split = False
        tabs.prop(u, "section", expand=not narrow)
        if u.section == "CUES":
            draw_cues(layout, u, sc, project, narrow)
        elif u.section == "SCENE":
            draw_scene(layout, u, project, narrow)
        elif u.section == "OUTPUT":
            draw_output(layout, u)
        else:
            draw_show(layout, u, project)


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
