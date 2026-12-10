"""Build native data blocks; animation evaluates inside Blender's dependency graph."""

import math
import bpy
from mathutils import Vector
from .paths import strokes
from . import atmosphere
from . import compat, festival, harbor, flames, model, design


def linear(hex_color):
    def channel(s):
        v = int(s, 16) / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return tuple(channel(hex_color[i : i + 2]) for i in (1, 3, 5)) + (1,)


def arrange(tree):
    """Place generated nodes in columns determined by their upstream links."""
    parents = {n.name: set() for n in tree.nodes}
    for link in tree.links:
        parents[link.to_node.name].add(link.from_node.name)
    ranks = {}

    def rank(name):
        if name not in ranks:
            ranks[name] = max((rank(p) + 1 for p in parents[name]), default=0)
        return ranks[name]

    rows = {}
    for node in tree.nodes:
        col = rank(node.name)
        node.location = (col * 240, -rows.get(col, 0) * 310)
        rows[col] = rows.get(col, 0) + 1


def trail_graph():
    for g in bpy.data.node_groups:
        if g.get("openpyro_graph") == 3:
            return g
    g = bpy.data.node_groups.new("OpenPyro • luminous trails", "GeometryNodeTree")
    g["openpyro_graph"] = 3
    for name, direction, typ in [
        ("Geometry", "INPUT", "Geometry"),
        ("Phase", "INPUT", "Float"),
        ("Persistence", "INPUT", "Float"),
        ("Width", "INPUT", "Float"),
        ("Drift", "INPUT", "Float"),
        ("Surface", "INPUT", "Material"),
        ("Haze", "INPUT", "Material"),
        ("Atmosphere", "INPUT", "Bool"),
        ("Geometry", "OUTPUT", "Geometry"),
    ]:
        g.interface.new_socket(
            name=name, in_out=direction, socket_type="NodeSocket" + typ
        )
    n, link = g.nodes.new, g.links.new
    inp, out = n("NodeGroupInput"), n("NodeGroupOutput")
    curve = n("GeometryNodeMeshToCurve")
    trim = n("GeometryNodeTrimCurve")
    tail = n("ShaderNodeMath")
    tail.operation = "SUBTRACT"
    link(inp.outputs["Phase"], tail.inputs[0])
    link(inp.outputs["Persistence"], tail.inputs[1])
    age = n("GeometryNodeInputNamedAttribute")
    age.data_type = "FLOAT"
    age.inputs["Name"].default_value = "spark_age"
    squared = n("ShaderNodeMath")
    squared.operation = "MULTIPLY"
    for socket in squared.inputs[:2]:
        link(age.outputs["Attribute"], socket)
    drift = n("ShaderNodeMath")
    drift.operation = "MULTIPLY"
    link(squared.outputs[0], drift.inputs[0])
    link(inp.outputs["Drift"], drift.inputs[1])
    offset = n("ShaderNodeCombineXYZ")
    link(drift.outputs[0], offset.inputs["X"])
    position = n("GeometryNodeSetPosition")
    link(inp.outputs["Geometry"], position.inputs["Geometry"])
    link(offset.outputs[0], position.inputs["Offset"])
    link(position.outputs["Geometry"], curve.inputs["Mesh"])
    link(curve.outputs[0], trim.inputs["Curve"])
    link(tail.outputs[0], trim.inputs["Start"])
    link(inp.outputs["Phase"], trim.inputs["End"])
    circle = n("GeometryNodeCurvePrimitiveCircle")
    circle.inputs["Resolution"].default_value = 4
    link(inp.outputs["Width"], circle.inputs["Radius"])
    tube = n("GeometryNodeCurveToMesh")
    highlight = n("GeometryNodeStoreNamedAttribute")
    highlight.domain = "POINT"
    highlight.data_type = "FLOAT"
    highlight.inputs["Name"].default_value = "trail_fraction"
    link(trim.outputs[0], highlight.inputs["Geometry"])
    link(highlight.outputs["Geometry"], tube.inputs["Curve"])
    link(circle.outputs[0], tube.inputs["Profile Curve"])
    progress = n("GeometryNodeSplineParameter")
    taper = n("ShaderNodeMath")
    taper.operation = "MULTIPLY_ADD"
    taper.inputs[1].default_value = 2.12
    taper.inputs[2].default_value = 0.105
    head = n("ShaderNodeMath")
    head.operation = "POWER"
    head.inputs[1].default_value = 4.2
    link(progress.outputs["Factor"], highlight.inputs["Value"])
    link(progress.outputs["Factor"], head.inputs[0])
    link(head.outputs[0], taper.inputs[0])
    link(taper.outputs[0], tube.inputs["Scale"])
    mat = n("GeometryNodeSetMaterial")
    link(tube.outputs[0], mat.inputs["Geometry"])
    link(inp.outputs["Surface"], mat.inputs["Material"])
    finish = n("ShaderNodeMath")
    finish.operation = "ADD"
    finish.inputs[0].default_value = 1
    link(inp.outputs["Persistence"], finish.inputs[1])
    started = n("ShaderNodeMath")
    started.operation = "GREATER_THAN"
    started.inputs[1].default_value = 0
    link(inp.outputs["Phase"], started.inputs[0])
    live = n("ShaderNodeMath")
    live.operation = "LESS_THAN"
    link(inp.outputs["Phase"], live.inputs[0])
    link(finish.outputs[0], live.inputs[1])
    both = n("FunctionNodeBooleanMath")
    both.operation = "AND"
    link(started.outputs[0], both.inputs[0])
    link(live.outputs[0], both.inputs[1])
    gate = n("GeometryNodeSwitch")
    gate.input_type = "GEOMETRY"
    link(both.outputs[0], gate.inputs["Switch"])
    sphere = n("GeometryNodeMeshIcoSphere")
    sphere.inputs["Subdivisions"].default_value = 2
    radius = n("ShaderNodeMath")
    radius.operation = "MULTIPLY_ADD"
    radius.inputs[1].default_value = 0.65
    radius.inputs[2].default_value = 0.06
    link(inp.outputs["Phase"], radius.inputs[0])
    link(radius.outputs[0], sphere.inputs["Radius"])
    fog = n("GeometryNodeSetMaterial")
    link(sphere.outputs[0], fog.inputs["Geometry"])
    link(inp.outputs["Haze"], fog.inputs["Material"])
    haze_switch = n("GeometryNodeSwitch")
    haze_switch.input_type = "GEOMETRY"
    link(inp.outputs["Atmosphere"], haze_switch.inputs["Switch"])
    link(fog.outputs[0], haze_switch.inputs["True"])
    join = n("GeometryNodeJoinGeometry")
    link(haze_switch.outputs[0], join.inputs["Geometry"])
    link(mat.outputs[0], join.inputs["Geometry"])
    link(join.outputs[0], gate.inputs["True"])
    link(gate.outputs[0], out.inputs[0])
    arrange(g)
    return g


def surface(c):
    m = bpy.data.materials.new("OpenPyro • " + c["kind"])
    m.diffuse_color = linear(c["color"])
    m.use_nodes = True
    nodes, link = m.node_tree.nodes, m.node_tree.links.new
    nodes.clear()
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "spark_age"
    ramp = nodes.new("ShaderNodeValToRGB")
    for element, color in zip(ramp.color_ramp.elements, (c["color"], c["end_color"])):
        element.color = linear(color)
    link(attr.outputs["Fac"], ramp.inputs[0])
    energy = nodes.new("ShaderNodeAttribute")
    energy.attribute_name = "spark_energy"
    em = nodes.new("ShaderNodeEmission")
    link(ramp.outputs["Color"], em.inputs["Color"])
    fraction = nodes.new("ShaderNodeAttribute")
    fraction.attribute_name = "trail_fraction"
    glow = nodes.new("ShaderNodeMath")
    glow.operation = "POWER"
    glow.inputs[1].default_value = 6
    link(fraction.outputs["Fac"], glow.inputs[0])
    intensity = nodes.new("ShaderNodeMath")
    intensity.operation = "MULTIPLY_ADD"
    intensity.inputs[1].default_value = 5.2
    intensity.inputs[2].default_value = 0.42
    link(glow.outputs[0], intensity.inputs[0])
    gain = nodes.new("ShaderNodeMath")
    gain.operation = "MULTIPLY"
    link(energy.outputs["Fac"], gain.inputs[0])
    link(intensity.outputs[0], gain.inputs[1])
    link(gain.outputs[0], em.inputs["Strength"])
    out = nodes.new("ShaderNodeOutputMaterial")
    coverage = nodes.new("ShaderNodeMath")
    coverage.operation = "MULTIPLY"
    coverage.use_clamp = True
    coverage.inputs[1].default_value = 3
    link(energy.outputs["Fac"], coverage.inputs[0])
    visible = nodes.new("ShaderNodeMixShader")
    link(coverage.outputs[0], visible.inputs[0])
    link(nodes.new("ShaderNodeBsdfTransparent").outputs[0], visible.inputs[1])
    link(em.outputs[0], visible.inputs[2])
    link(visible.outputs[0], out.inputs["Surface"])
    arrange(m.node_tree)
    return m


def smoke_material():
    existing = next((m for m in bpy.data.materials if m.get("openpyro_smoke_05")), None)
    if existing:
        return existing
    m = bpy.data.materials.new("OpenPyro • suspended smoke")
    m["openpyro_smoke_05"] = True
    m.use_nodes = True
    n, link = m.node_tree.nodes, m.node_tree.links.new
    n.clear()
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.7
    noise.inputs["Detail"].default_value = 3.0
    coord = n.new("ShaderNodeTexCoord")
    link(coord.outputs["Object"], noise.inputs["Vector"])
    density = n.new("ShaderNodeValToRGB")
    for e, pos, val in zip(density.color_ramp.elements, (0.35, 0.7), (0, 0.24)):
        e.position, e.color = pos, (val, val, val, 1)
    link(noise.outputs["Fac"], density.inputs["Fac"])
    vol = n.new("ShaderNodeVolumeScatter")
    vol.inputs["Color"].default_value = (0.65, 0.72, 0.80, 1)
    distance = n.new("ShaderNodeVectorMath")
    distance.operation = "LENGTH"
    link(coord.outputs["Object"], distance.inputs[0])
    falloff = n.new("ShaderNodeMapRange")
    falloff.interpolation_type = "SMOOTHSTEP"
    falloff.inputs["From Min"].default_value = 0.08
    falloff.inputs["From Max"].default_value = 0.98
    falloff.inputs["To Min"].default_value = 0.85
    falloff.inputs["To Max"].default_value = 0
    link(distance.outputs["Value"], falloff.inputs["Value"])
    softened = n.new("ShaderNodeMath")
    softened.operation = "MULTIPLY"
    link(density.outputs["Color"], softened.inputs[0])
    link(falloff.outputs[0], softened.inputs[1])
    strength = n.new("ShaderNodeMath")
    strength.operation = "MULTIPLY"
    link(softened.outputs[0], strength.inputs[0])
    link(n.new("ShaderNodeObjectInfo").outputs["Alpha"], strength.inputs[1])
    link(strength.outputs[0], vol.inputs["Density"])
    out = n.new("ShaderNodeOutputMaterial")
    link(vol.outputs[0], out.inputs["Volume"])
    arrange(m.node_tree)
    return m


def drive(driver, scene, strip, expression):
    for name, prop in (("begin", compat.START), ("span", compat.DURATION)):
        var = driver.variables.new()
        var.name = name
        var.targets[0].id_type = "SCENE"
        var.targets[0].id = scene
        var.targets[0].data_path = strip.path_from_id(prop)
    driver.expression = expression


def make_visual(scene, c, strip, effects):
    layers = effects.get(c["kind"])
    if not layers:
        return make_layer(scene, c, strip)
    built = []
    try:
        for i, layer in enumerate(layers):
            spec = dict(
                c,
                size=c["size"] * layer["spread"],
                seed=c["seed"] + i,
                color=layer["color"],
                end_color=layer["end_color"],
            )
            obj = make_layer(scene, spec, strip, layer)
            if i:
                del obj["openpyro_id"]
                obj["openpyro_layer"] = True
                obj.parent = built[0]
                obj.location = (0, 0, 0)
                obj.scale = (layer["spread"] / layers[0]["spread"],) * 3
            built.append(obj)
        return built[0]
    except Exception:
        if built:
            drop_visual(built[0])
        raise


def make_layer(scene, c, strip, layer=None):
    if c["kind"] in model.FLAMES:
        return flames.build(scene, c, strip, drive, linear, arrange)
    verts, edges, ages, energy = [], [], [], []
    curves = design.paths(layer, c["seed"]) if layer else strokes(c["kind"], c["seed"])
    for i, path in enumerate(curves):
        origin = len(verts)
        verts.extend(path)
        edges.extend((origin + j, origin + j + 1) for j in range(len(path) - 1))
        for j in range(len(path)):
            t = j / (len(path) - 1)
            ages.append(t)
            light = (2.6 + 4 * (0.5 + 0.5 * math.sin(i * 117.1))) * (1 - 0.82 * t**3)
            if c["kind"] in ("Glitter", "Strobe", "Crackling") or (
                layer and layer["shape"] == "Glitter"
            ):
                light *= (
                    0.015
                    + 1.8
                    * max(
                        0,
                        math.sin(i * 4.3 + j * (2.8 if c["kind"] == "Strobe" else 1.7)),
                    )
                    ** 4
                )
            if c["kind"] in ("Kamuro", "Pistil", "Spider", "Dahlia"):
                flicker = 0.45 + 0.55 * math.sin(i * 46.2 + j * 2.41) ** 2
                light *= 2.5 * flicker * max(0, 1 - t**5)
            fade = min(1.0, (1 - t) * (2.9 + 0.55 * math.cos(i * 2.73)))
            if layer:
                fade = min(1, (1 - t) / layer["fade"])
            if c["kind"] == "Kamuro":
                life = 0.71 + 0.29 * (0.5 + 0.5 * math.sin(i * 23.7))
                fade = min(1, max(0, (life - t) * 5))
                light *= 0.42 + 0.58 * math.sin(i * 13 + j * 0.48) ** 2
            if c["kind"] == "Pistil":
                fade = (
                    min(1, max(0, (1 - t) * 5))
                    if i % 3 == 0
                    else min(1, max(0, (0.8 - t) * 3.2))
                )
            if c["kind"] == "Spider" or (layer and layer.get("profile") == "Broken"):
                light *= 0.008 + 2.4 * max(0, math.cos(t * 50 + i * 0.37)) ** 2
            if layer:
                light *= layer.get("brightness", 1)
            energy.append(light * fade * fade * (3 - 2 * fade))
    mesh = bpy.data.meshes.new(c["kind"])
    mesh.from_pydata(verts, edges, [])
    mesh.update()
    for name, values in (("spark_age", ages), ("spark_energy", energy)):
        mesh.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", values)
    obj = bpy.data.objects.new(c["kind"], mesh)
    scene.collection.objects.link(obj)
    obj["openpyro_id"] = c["id"]
    obj.location = (c["x"], c["y"], c["z"])
    obj.scale = (c["size"],) * 3
    m = surface(c)
    mesh.materials.append(m)
    group = trail_graph()
    mod = obj.modifiers.new("Luminous trails", "NODES")
    mod.node_group = group
    keys = {
        s.name: s.identifier for s in group.interface.items_tree if s.in_out == "INPUT"
    }
    length = {
        "Willow": 0.46,
        "Chrysanthemum": 0.32,
        "Palm": 0.38,
        "Comet": 0.64,
        "Fountain": 0.27,
        "Ring": 0.045,
        "Kamuro": 0.52,
        "Dahlia": 0.19,
        "Pistil": 0.044,
        "Spider": 0.47,
        "Glitter": 0.10,
    }.get(c["kind"], 0.16)
    if layer:
        length = layer["tail"]
    compat.set_input(mod, keys["Persistence"], length)
    compat.set_input(
        mod,
        keys["Width"],
        0.009
        if c["kind"] == "Spider"
        else 0.006
        if c["kind"] in ("Palm", "Comet")
        else 0.003,
    )
    compat.set_input(mod, keys["Surface"], m)
    compat.set_input(mod, keys["Haze"], smoke_material())
    compat.set_input(mod, keys["Atmosphere"], False)
    driver = compat.input_driver(mod, keys["Phase"])
    u = "max(0,min(1,(frame-begin)/max(1,span-1)))"
    speed = 2.8 if c["kind"] == "Spider" else 1.45 if c["kind"] == "Kamuro" else 2.15
    delay = layer["delay"] if layer else 0
    if delay:
        u = f"max(0,min(1,((frame-begin)/max(1,span-1)-{delay})/(1-{delay})))"
    drive(driver, scene, strip, f"(1-(1-{u})**{speed})*(1+{length})")
    light = bpy.data.lights.new("OpenPyro • flash", "POINT")
    lamp = bpy.data.objects.new("Cue illumination", light)
    scene.collection.objects.link(lamp)
    lamp.parent = obj
    lamp["openpyro_lamp"] = True
    light.color = linear(c["color"])[:3]
    light.shadow_soft_size = 0.7
    drive(
        light.driver_add("energy").driver,
        scene,
        strip,
        f"{155 * c['size'] ** 2}*(frame>=begin+span*{delay})*max(0,(1-(frame-begin)/span)/(1-{delay}))**3",
    )
    if not layer or not layer["delay"]:
        atmosphere.attach(scene, obj, strip, smoke_material(), drive)
    return obj


def drop_visual(o):
    for child in list(o.children):
        if child.get("openpyro_smoke"):
            mesh = child.data
            bpy.data.objects.remove(child, do_unlink=True)
            bpy.data.meshes.remove(mesh)
        elif child.get("openpyro_layer"):
            drop_visual(child)
        elif child.get("openpyro_lamp"):
            light = child.data
            bpy.data.objects.remove(child, do_unlink=True)
            if not light.users:
                bpy.data.lights.remove(light)
    mesh = o.data
    materials = list(mesh.materials)
    bpy.data.objects.remove(o, do_unlink=True)
    if not mesh.users:
        bpy.data.meshes.remove(mesh)
    for m in materials:
        if m and not m.users:
            bpy.data.materials.remove(m)


def landscape(scene):
    """Original layered ridgelines give the audience view a horizon and scale."""
    for layer, depth in enumerate((31, 22, 15)):
        verts, faces = [], []
        for i in range(101):
            x = i - 50
            z = (
                -1.6
                + 0.38 * layer
                + 0.35 * math.sin(0.19 * x + layer)
                + 0.19 * math.sin(0.54 * x + 2 * layer)
                + 0.08 * math.cos(1.4 * x)
            )
            verts.extend(((x, depth, -20), (x, depth, z)))
            if i:
                n = 2 * i
                faces.append((n - 2, n, n + 1, n - 1))
        mesh = bpy.data.meshes.new("Ridge")
        mesh.from_pydata(verts, [], faces)
        obj = bpy.data.objects.new("Horizon ridge", mesh)
        scene.collection.objects.link(obj)
        mat = bpy.data.materials.new("Horizon silhouette")
        mat.use_nodes = True
        shader = mat.node_tree.nodes.get("Principled BSDF")
        shade = (0.027, 0.048, 0.083)[2 - layer]
        shader.inputs["Base Color"].default_value = (
            shade * 0.6,
            shade * 0.77,
            shade,
            1,
        )
        mesh.materials.append(mat)


def setup(scene):
    scene.sequence_editor_create()
    scene["openpyro_preview_engine"] = scene.render.engine
    scene.render.use_sequencer = False
    # Background workers may lack a graphics context for GPU compositing.
    if bpy.app.background:
        scene.render.compositor_device = "CPU"
    scene.sync_mode = "AUDIO_SYNC"
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.render.resolution_percentage = 100
    scene.world = bpy.data.worlds.new("OpenPyro • sky")
    scene.world.use_nodes = True
    landscape(scene)
    world = scene.world.node_tree
    coords = world.nodes.new("ShaderNodeTexCoord")
    axis = world.nodes.new("ShaderNodeSeparateXYZ")
    world.links.new(coords.outputs["Generated"], axis.inputs[0])
    sky = world.nodes.new("ShaderNodeValToRGB")
    sky.name = "Sky gradient"
    sky.color_ramp.elements[1].position = 0.37
    world.links.new(axis.outputs["Z"], sky.inputs["Fac"])
    world.links.new(sky.outputs["Color"], world.nodes["Background"].inputs["Color"])
    cam = bpy.data.cameras.new("Show lens")
    obj = bpy.data.objects.new("OpenPyro • audience", cam)
    scene.collection.objects.link(obj)
    obj["openpyro_camera"] = True
    obj.location = (0, -26, 6.8)
    obj.rotation_euler = (
        (Vector((0, 0, 6)) - obj.location).to_track_quat("-Z", "Y").to_euler()
    )
    cam.lens = 38
    scene.camera = obj
    if hasattr(scene, "compositing_node_group"):
        tree = bpy.data.node_groups.new("OpenPyro • bloom", "CompositorNodeTree")
        scene.compositing_node_group = tree
        tree.interface.new_socket(
            name="Image", in_out="OUTPUT", socket_type="NodeSocketColor"
        )
        output_type = "NodeGroupOutput"
    else:
        scene.use_nodes = True
        tree = scene.node_tree
        output_type = "CompositorNodeComposite"
    tree.nodes.clear()
    source = tree.nodes.new("CompositorNodeRLayers")
    source.scene = scene
    glare = tree.nodes.new("CompositorNodeGlare")
    if glare.inputs.get("Type"):
        glare.inputs["Type"].default_value = "Fog Glow"
        glare.inputs["Quality"].default_value = "Medium"
    else:
        glare.glare_type = "FOG_GLOW"
        glare.quality = "MEDIUM"
    output = tree.nodes.new(output_type)
    tree.links.new(source.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], output.inputs["Image"])
    arrange(tree)
    arrange(world)


def configure(scene, p):
    scene.render.fps = p["fps"]
    scene["smoke_density"] = p["smoke_density"]
    scene["smoke_drift"] = p["smoke_drift"]
    scene["openpyro_volumes"] = bool(
        p["smoke"] and p["quality"] == "Cinema" and p["smoke_density"] > 0
    )
    scene.view_settings.exposure = p["exposure"]
    scene.render.use_motion_blur = p["shutter"] > 0
    scene.render.motion_blur_shutter = p["shutter"]
    tree = (
        scene.compositing_node_group
        if hasattr(scene, "compositing_node_group")
        else scene.node_tree
    )
    glare = next((n for n in tree.nodes if n.type == "GLARE"), None)
    if glare and glare.inputs.get("Strength"):
        glare.inputs["Strength"].default_value = p["glow"]
        threshold = glare.inputs["Threshold"]
        driver = threshold.driver_add("default_value").driver
        if not driver.variables:
            lens = driver.variables.new()
            lens.name = "lens"
            lens.targets[0].id_type = "SCENE"
            lens.targets[0].id = scene
            lens.targets[0].data_path = "camera.data.lens"
        driver.expression = "1.65+min(1,max(0,(lens-38)/50))"
    elif glare:
        glare.mix = p["glow"] - 1
    for puff in (o for o in scene.objects if o.get("openpyro_smoke")):
        puff.hide_viewport = not scene["openpyro_volumes"]
    offline = p["quality"] == "Cinema" or bpy.app.background
    scene.render.engine = "CYCLES" if offline else scene["openpyro_preview_engine"]
    scene.cycles.samples = 32 if p["quality"] == "Cinema" else 4
    scene.cycles.use_denoising = p["quality"] == "Cinema"
    for obj in scene.objects:
        if obj.get("openpyro_id") or obj.get("openpyro_layer"):
            mod = obj.modifiers.get("Luminous trails")
            if mod:
                socket = mod.node_group.interface.items_tree["Atmosphere"].identifier
                compat.set_input(mod, socket, False)
                drift = mod.node_group.interface.items_tree.get("Drift")
                if drift:
                    compat.set_input(mod, drift.identifier, p["wind"])
                obj.update_tag()
    sky = scene.world.node_tree.nodes["Sky gradient"].color_ramp
    horizon, zenith = {
        "Night": ((0.016, 0.021, 0.047, 1), (0.002, 0.004, 0.014, 1)),
        "Dusk": ((0.20, 0.096, 0.14, 1), (0.024, 0.035, 0.10, 1)),
        "Day": ((0.48, 0.62, 0.75, 1), (0.18, 0.37, 0.68, 1)),
    }[p["environment"]]
    sky.elements[0].color, sky.elements[1].color = horizon, zenith
    harbor.stage(scene, p["camera"] == "Harbor")
    festival.set_visible(scene, p["camera"] == "Stage View")
    if p["camera"] == "Stage View":
        festival.activate(scene)
        return
    obj = next((o for o in scene.objects if o.get("openpyro_camera")), None)
    if not obj:
        obj = next(
            (
                o
                for o in scene.objects
                if o.type == "CAMERA" and o.name.startswith("OpenPyro • audience")
            ),
            None,
        )
    if not obj:
        return
    previous = scene.get("openpyro_last_preset")
    if previous == p["camera"] and (
        previous != "Orbit" or scene.get("openpyro_last_end") == scene.frame_end
    ):
        return
    scene["openpyro_last_preset"] = p["camera"]
    scene["openpyro_last_end"] = scene.frame_end
    scene.camera = obj
    obj.animation_data_clear()
    if obj.data.get("openpyro_harbor_lens"):
        obj.data.animation_data_clear()
        del obj.data["openpyro_harbor_lens"]
    if p["camera"] == "Harbor":
        obj.data["openpyro_harbor_lens"] = True
        harbor.animate(scene)
        return
    center = Vector((0, 0, 6))

    def pose(xyz):
        obj.location = xyz
        obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()

    if p["camera"] == "Orbit":
        for f, pos in ((1, (-9, -28, 8)), (scene.frame_end, (9, -28, 8))):
            pose(pos)
            obj.keyframe_insert(data_path="location", frame=f)
            obj.keyframe_insert(data_path="rotation_euler", frame=f)
    else:
        pose((0, -36, 8) if p["camera"] == "Wide" else (0, -26, 6.8))
    obj.data.lens = 38
