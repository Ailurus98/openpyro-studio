"""Build native data blocks; animation evaluates inside Blender's dependency graph."""

import math

import bpy
import numpy as np
from mathutils import Vector

from . import (
    atmosphere,
    compat,
    design,
    embers,
    festival,
    flames,
    harbor,
    model,
    optics,
    particles,
    photography,
    physics,
    simulation,
)
from .paths import CROWNS, FANS, strokes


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


def trail_graph(timed=False):
    version = 5 if timed else 3
    for g in bpy.data.node_groups:
        if g.get("openpyro_graph") == version:
            return g
    g = bpy.data.node_groups.new("OpenPyro • luminous trails", "GeometryNodeTree")
    g["openpyro_graph"] = version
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
    phase = inp.outputs["Phase"]

    def attribute(name, typ="FLOAT"):
        field = n("GeometryNodeInputNamedAttribute")
        field.data_type = typ
        field.inputs["Name"].default_value = name
        return field.outputs["Attribute"]

    source = inp.outputs["Geometry"]
    if timed:
        # The per-spline clock is constant on every vertex of one grain.
        # Cull inactive curves before evaluating geometry, including on seeks.
        def op(name, x, y):
            node = n("ShaderNodeMath")
            node.operation = name
            link(x, node.inputs[0])
            if isinstance(y, float):
                node.inputs[1].default_value = y
            else:
                link(y, node.inputs[1])
            return node.outputs[0]

        phase = op(
            "DIVIDE",
            op("SUBTRACT", phase, attribute("release")),
            attribute("burn_span"),
        )
        discard = n("GeometryNodeDeleteGeometry")
        discard.domain = "POINT"
        link(source, discard.inputs["Geometry"])
        link(
            op("MAXIMUM", op("LESS_THAN", phase, 0.0), op("GREATER_THAN", phase, 1.0)),
            discard.inputs["Selection"],
        )
        source = discard.outputs[0]
    link(phase, tail.inputs[0])
    link(attribute("cooling") if timed else inp.outputs["Persistence"], tail.inputs[1])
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
    link(source, position.inputs["Geometry"])
    link(offset.outputs[0], position.inputs["Offset"])
    geometry = position.outputs["Geometry"]
    if timed:
        # Trim by elapsed time, not distance. A temporary straight line gives
        # each simulated time step the same length, even at the apex.
        capture = n("GeometryNodeStoreNamedAttribute")
        capture.domain = "POINT"
        capture.data_type = "FLOAT_VECTOR"
        capture.inputs["Name"].default_value = "trajectory"
        link(geometry, capture.inputs["Geometry"])
        link(n("GeometryNodeInputPosition").outputs[0], capture.inputs["Value"])
        clock = n("ShaderNodeCombineXYZ")
        link(age.outputs["Attribute"], clock.inputs["X"])
        proxy = n("GeometryNodeSetPosition")
        link(capture.outputs[0], proxy.inputs["Geometry"])
        link(clock.outputs[0], proxy.inputs["Position"])
        geometry = proxy.outputs[0]
    link(geometry, curve.inputs["Mesh"])
    link(curve.outputs[0], trim.inputs["Curve"])
    link(tail.outputs[0], trim.inputs["Start"])
    link(phase, trim.inputs["End"])
    circle = n("GeometryNodeCurvePrimitiveCircle")
    circle.inputs["Resolution"].default_value = 4
    link(inp.outputs["Width"], circle.inputs["Radius"])
    tube = n("GeometryNodeCurveToMesh")
    highlight = n("GeometryNodeStoreNamedAttribute")
    highlight.domain = "POINT"
    highlight.data_type = "FLOAT"
    highlight.inputs["Name"].default_value = "trail_fraction"
    trimmed = trim.outputs[0]
    if timed:
        restore = n("GeometryNodeSetPosition")
        link(trimmed, restore.inputs["Geometry"])
        link(attribute("trajectory", "FLOAT_VECTOR"), restore.inputs["Position"])
        trimmed = restore.outputs[0]
    link(trimmed, highlight.inputs["Geometry"])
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
    if timed:
        head.inputs[1].default_value = 1.8
        taper.inputs[1].default_value = 1.42
        taper.inputs[2].default_value = 0.18
        radius = n("ShaderNodeMath")
        radius.operation = "MULTIPLY"
        link(taper.outputs[0], radius.inputs[0])
        link(attribute("spark_radius"), radius.inputs[1])
        link(radius.outputs[0], tube.inputs["Scale"])
    else:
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


def surface(c, timed=False):
    m = bpy.data.materials.new("OpenPyro • " + c["kind"])
    m.diffuse_color = linear(c["color"])
    # The cue lamp handles direct lighting. Avoid sampling every spark triangle.
    if hasattr(m.cycles, "emission_sampling"):
        m.cycles.emission_sampling = "NONE"
    m.use_nodes = True
    nodes, link = m.node_tree.nodes, m.node_tree.links.new
    nodes.clear()
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "spark_heat" if timed else "spark_age"
    ramp = nodes.new("ShaderNodeValToRGB")
    for element, color in zip(ramp.color_ramp.elements, (c["color"], c["end_color"])):
        element.color = linear(color)
    if timed:
        ramp.color_ramp.interpolation = "EASE"
        ramp.color_ramp.elements.new(0.38).color = linear(c["color"])
        if (
            c["kind"] in simulation.PROFILES
            and simulation.PROFILES[c["kind"]].warmth > 0.6
        ):
            ramp.color_ramp.elements.new(0.87).color = (1, 0.24, 0.033, 1)
    if c["kind"] in particles.GHOSTS + particles.BREAKS:
        ramp.color_ramp.elements.new(0.58).color = (1, 0.81, 0.46, 1)
    link(attr.outputs["Fac"], ramp.inputs[0])
    energy = nodes.new("ShaderNodeAttribute")
    energy.attribute_name = "spark_energy"
    em = nodes.new("ShaderNodeEmission")

    fraction = nodes.new("ShaderNodeAttribute")
    fraction.attribute_name = "trail_fraction"
    glow = nodes.new("ShaderNodeMath")
    glow.operation = "POWER"
    glow.inputs[1].default_value = 6
    link(fraction.outputs["Fac"], glow.inputs[0])
    hot = nodes.new("ShaderNodeMixRGB")
    hot.blend_type = "SCREEN"
    hot.inputs[2].default_value = (0.045, 0.035, 0.022, 1)
    link(glow.outputs[0], hot.inputs[0])
    color = ramp.outputs["Color"]
    if timed and c["kind"] != "Ascent":
        # Confine the hot tip to a smaller fraction of the luminous spline.
        glow.inputs[1].default_value = 11
        hot.inputs[2].default_value = (0.021, 0.016, 0.01, 1)
        # Vapor color remains artist-controlled. Older deposits and cooling
        # stars gradually expose the incandescent component.
        cooling = nodes.new("ShaderNodeMath")
        cooling.operation = "MULTIPLY_ADD"
        cooling.inputs[1].default_value = -0.46
        cooling.inputs[2].default_value = 0.46
        link(fraction.outputs["Fac"], cooling.inputs[0])
        burn = nodes.new("ShaderNodeMath")
        burn.operation = "MULTIPLY_ADD"
        burn.use_clamp = True
        link(attr.outputs["Fac"], burn.inputs[0])
        burn.inputs[1].default_value = 0.84
        link(cooling.outputs[0], burn.inputs[2])
        temperature = nodes.new("ShaderNodeMapRange")
        temperature.inputs["To Min"].default_value = 5250
        temperature.inputs["To Max"].default_value = 1300
        link(burn.outputs[0], temperature.inputs[0])
        thermal = nodes.new("ShaderNodeBlackbody")
        link(temperature.outputs[0], thermal.inputs[0])
        tint = nodes.new("ShaderNodeMath")
        tint.operation = "MULTIPLY_ADD"
        link(burn.outputs[0], tint.inputs[0])
        tint.inputs[1].default_value = 0.55
        tint.inputs[2].default_value = 0.035
        mix = nodes.new("ShaderNodeMixRGB")
        link(tint.outputs[0], mix.inputs[0])
        link(color, mix.inputs[1])
        link(thermal.outputs[0], mix.inputs[2])
        # Only the first deposited segment gets the white ignition color.
        # spark_age is cue time, including for detached fragments.
        age = nodes.new("ShaderNodeAttribute")
        age.attribute_name = "spark_age"
        flash = nodes.new("ShaderNodeMapRange")
        flash.inputs["From Max"].default_value = 1 / 64
        flash.inputs["To Min"].default_value = 1
        flash.inputs["To Max"].default_value = 0
        link(age.outputs["Fac"], flash.inputs[0])
        core = nodes.new("ShaderNodeMixRGB")
        core.inputs[2].default_value = (2.4, 2.26, 2.02, 1)
        link(flash.outputs[0], core.inputs[0])
        link(mix.outputs[0], core.inputs[1])
        color = core.outputs[0]
    link(color, hot.inputs[1])
    link(hot.outputs[0], em.inputs["Color"])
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


def smoke_material(shell=False):
    tag = "openpyro_hollow_smoke" if shell else "openpyro_smoke_06"
    existing = next((m for m in bpy.data.materials if m.get(tag)), None)
    if existing:
        return existing
    m = bpy.data.materials.new("OpenPyro • suspended smoke")
    m[tag] = True
    m.cycles.volume_step_rate = 4.0
    m.use_nodes = True
    n, link = m.node_tree.nodes, m.node_tree.links.new
    n.clear()
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.7
    noise.noise_dimensions = "4D"
    noise.inputs["W"].driver_add("default_value").driver.expression = "frame*.009"
    noise.inputs["Detail"].default_value = 3.0
    noise.inputs["Roughness"].default_value = 0.68
    noise.inputs["Distortion"].default_value = 0.45
    coord = n.new("ShaderNodeTexCoord")
    # Stable per-volume phase avoids stamping identical puff interiors.
    offset = n.new("ShaderNodeVectorMath")
    offset.operation = "ADD"
    shift = n.new("ShaderNodeVectorMath")
    shift.operation = "SCALE"
    shift.inputs[0].default_value = (7.1, -9.3, 5.2)
    info = n.new("ShaderNodeObjectInfo")
    link(info.outputs["Random"], shift.inputs["Scale"])
    link(coord.outputs["Object"], offset.inputs[0])
    link(shift.outputs[0], offset.inputs[1])
    link(offset.outputs[0], noise.inputs["Vector"])
    density = n.new("ShaderNodeValToRGB")
    for e, pos, val in zip(density.color_ramp.elements, (0.39, 0.65), (0, 0.55)):
        e.position, e.color = pos, (val, val, val, 1)
    link(noise.outputs["Fac"], density.inputs["Fac"])
    vol = n.new("ShaderNodeVolumeScatter")
    vol.inputs["Color"].default_value = (0.65, 0.72, 0.80, 1)
    vol.inputs["Anisotropy"].default_value = 0.24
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
    envelope = falloff.outputs[0]
    if shell:
        # Eroded outer skin with a low-density center.
        rim = n.new("ShaderNodeMapRange")
        rim.interpolation_type = "SMOOTHSTEP"
        rim.inputs["From Min"].default_value = 0.12
        rim.inputs["From Max"].default_value = 0.53
        rim.inputs["To Min"].default_value = 0.04
        rim.inputs["To Max"].default_value = 1.28
        link(distance.outputs["Value"], rim.inputs[0])
        shell_mask = n.new("ShaderNodeMath")
        shell_mask.operation = "MULTIPLY"
        link(rim.outputs[0], shell_mask.inputs[0])
        link(envelope, shell_mask.inputs[1])
        envelope = shell_mask.outputs[0]
    link(envelope, softened.inputs[1])
    strength = n.new("ShaderNodeMath")
    strength.operation = "MULTIPLY"
    link(softened.outputs[0], strength.inputs[0])
    link(info.outputs["Alpha"], strength.inputs[1])
    link(strength.outputs[0], vol.inputs["Density"])
    out = n.new("ShaderNodeOutputMaterial")
    # Approximate cool sky fill in thin wakes between flashes.
    fill = n.new("ShaderNodeEmission")
    link(info.outputs["Color"], fill.inputs["Color"])
    link(strength.outputs[0], fill.inputs["Strength"])
    combined = n.new("ShaderNodeAddShader")
    link(vol.outputs[0], combined.inputs[0])
    link(fill.outputs[0], combined.inputs[1])
    link(combined.outputs[0], out.inputs["Volume"])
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


def timed_object(scene, c, strip, paths, width, phase, fragments=None):
    verts, edges = [], []
    data = {
        k: []
        for k in ("spark_age", "spark_energy", "spark_heat", "spark_radius", "cooling")
    }
    # A camera moving through the shell can resolve the tube diameter.
    # Narrow the primary when the fragments carry the residual light.
    gain = 4.8 if c["kind"] == "Ascent" else 2.7
    if fragments is not None:
        gain = 3.9
    core_radius = 0.52 if fragments is not None else 1.0
    for path in paths:
        n = len(path.points)
        origin = len(verts)
        verts.extend(path.points)
        edges.extend((i, i + 1) for i in range(origin, origin + n - 1))
        data["spark_age"].extend(j / (n - 1) for j in range(n))
        data["spark_energy"].extend(gain * v for v in path.energy)
        data["spark_heat"].extend(path.heat)
        data["spark_radius"].extend(
            path.width * core_radius * (1 - 0.36 * np.asarray(path.heat))
        )
        data["cooling"].extend([path.tail] * n)
    data["release"] = np.zeros(len(verts), dtype="f")
    data["burn_span"] = np.ones(len(verts), dtype="f")
    if fragments is not None:
        f = fragments
        n = embers.KNOTS
        first = len(verts)
        ids = np.arange(f.points.shape[0] * n, dtype=np.int32).reshape(-1, n) + first
        child_edges = np.stack([ids[:, :-1], ids[:, 1:]], axis=-1).reshape(-1, 2)
        verts = np.vstack((np.asarray(verts, dtype="f"), f.points.reshape(-1, 3)))
        edges = np.vstack((np.asarray(edges, dtype=np.int32), child_edges))
        attrs = {
            "release": np.repeat(f.release, n),
            "burn_span": np.repeat(f.duration, n),
            "spark_age": f.release[:, None]
            + f.duration[:, None] * np.linspace(0, 1, n),
            "spark_energy": f.energy * 19.5,
            "spark_heat": f.heat,
            "spark_radius": f.radius[:, None] * 0.80 * (1 - 0.36 * f.heat),
            "cooling": np.repeat(f.tail, n),
        }
        for name, values in attrs.items():
            data[name] = np.concatenate(
                (
                    np.asarray(data[name], dtype="f"),
                    np.asarray(values, dtype="f").ravel(),
                )
            )
    mesh = bpy.data.meshes.new(c["kind"])
    mesh.vertices.add(len(verts))
    mesh.vertices.foreach_set("co", np.asarray(verts, dtype="f").ravel())
    mesh.edges.add(len(edges))
    mesh.edges.foreach_set("vertices", np.asarray(edges, dtype=np.int32).ravel())
    mesh.update()
    for name, values in data.items():
        mesh.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", values)
    obj = bpy.data.objects.new(c["kind"], mesh)
    scene.collection.objects.link(obj)
    mat = surface(c, True)
    mesh.materials.append(mat)
    # Active splines appear and expire independently. Interpolating the
    # vertex indices of two different mesh topologies creates false streaks.
    obj.cycles.use_deform_motion = False
    mod = obj.modifiers.new("Luminous trails", "NODES")
    group = trail_graph(True)
    mod.node_group = group
    keys = {
        s.name: s.identifier for s in group.interface.items_tree if s.in_out == "INPUT"
    }
    for k, val in [
        # The object gate must stay open for the last detached curve.
        ("Persistence", max(0.0, float(np.max(f.release + f.duration)) - 1)
         if fragments is not None and physics.options()["tail"] else 0.0),
        ("Width", width),
        ("Surface", mat),
        ("Atmosphere", False),
    ]:
        compat.set_input(mod, keys[k], val)
    drive(compat.input_driver(mod, keys["Phase"]), scene, strip, phase)
    return obj


def reflection_lights(scene, parent, strip, paths, c):
    """Compress many subpixel emitters into moving glossy-only light samples.

    For each time sample, integrate flux and its spatial centroid within
    sectors of the shell. Driver F-curves map strip time to the cached values.
    """
    primary = [s for s in paths if not s.birth]
    xyz = np.asarray([s.points for s in primary])
    energy = np.asarray([s.energy for s in primary])
    # Average small flickers, preserving the extinction of each group.
    energy = np.pad(energy, ((0, 0), (1, 1)), mode="edge")
    energy = (energy[:, :-2] + 2 * energy[:, 1:-1] + energy[:, 2:]) * 0.25
    energy[:, 0] = energy[:, -1] = 0.0
    order = np.argsort(xyz[:, 14, 0])

    def curve(fc, values):
        drive(fc.driver, scene, strip, "(frame-begin)*64/max(1,span-1)")
        for modifier in list(fc.modifiers):
            fc.modifiers.remove(modifier)
        fc.keyframe_points.add(len(values))
        for i, (key, val) in enumerate(zip(fc.keyframe_points, values)):
            key.co = (i, float(val))
            key.interpolation = "LINEAR"
        fc.extrapolation = "CONSTANT"
        fc.update()

    for group in np.array_split(order, 5):
        if not len(group):
            continue
        weights = energy[group]
        flux = weights.sum(axis=0)
        center = (xyz[group] * weights[:, :, None]).sum(axis=0) / np.maximum(
            1.0e-6, flux[:, None]
        )
        light = bpy.data.lights.new("Reflected star light", "POINT")
        lamp = bpy.data.objects.new("Water reflection", light)
        lamp.parent = parent
        lamp["openpyro_lamp"] = True
        lamp["openpyro_reflection"] = True
        scene.collection.objects.link(lamp)
        lamp.visible_diffuse = lamp.visible_transmission = (
            lamp.visible_volume_scatter
        ) = False
        light.diffuse_factor = light.volume_factor = light.transmission_factor = 0
        light.shadow_soft_size = 0.75
        light.color = linear(c["color"])[:3]
        light.cycles.max_bounces = 0
        for axis in range(3):
            curve(lamp.driver_add("location", axis), center[:, axis])
        curve(light.driver_add("energy"), np.minimum(900, flux * 1.04 * c["size"] ** 2))


def motion_layer(scene, c, strip):
    paths, fragments = embers.trails(
        c,
        scene.get("openpyro_variation", optics.DEFAULTS["irregularity"]),
        scene.get("openpyro_turbulence", optics.DEFAULTS["turbulence"]),
        scene.get("openpyro_ember_density", 0.0),
        scene["openpyro_wind"],
        scene.render.fps,
    )
    obj = timed_object(
        scene,
        c,
        strip,
        paths,
        0.00325 if c["kind"] == "Spider" else 0.00205,
        # A sub-frame core bridges the exact strip boundary where the lift ends.
        ("max(.002*(frame>=begin),(frame-begin)/max(1,span-1))"
         if physics.options()["tail"] else
         "min(1,max(.002*(frame>=begin),(frame-begin)/max(1,span-1)))"),
        fragments,
    )
    obj["openpyro_embers"] = 0 if fragments is None else len(fragments.release)
    obj["openpyro_id"] = c["id"]
    obj.location = (c["x"], c["y"], c["z"])
    obj.scale = (c["size"],) * 3
    light = bpy.data.lights.new("Burst spill", "POINT")
    lamp = bpy.data.objects.new("Cue illumination", light)
    scene.collection.objects.link(lamp)
    lamp.parent = obj
    lamp["openpyro_lamp"] = True
    light.color = linear(c["color"])[:3]
    light.shadow_soft_size = max(0.08, c["size"] * 0.07)
    pulse = f"max(0,1-max(0,frame-begin)/{0.042 * scene.render.fps:.6f})**2"
    for j, (base, hot) in enumerate(zip(light.color, (1.0, 0.94, 0.84))):
        drive(
            light.driver_add("color", j).driver,
            scene,
            strip,
            f"{base:.6f}+({hot - base:.6f})*{pulse}",
        )
    drive(
        light.driver_add("energy").driver,
        scene,
        strip,
        f"{c['size'] ** 2 * 110}*(frame>=begin)*(1.7*{pulse}+.085*max(0,1-(frame-begin)/span)**2)",
    )
    mat = smoke_material()
    atmosphere.attach(
        scene, obj, strip, smoke_material(shell=True), drive, seed=c["seed"]
    )
    waterfront = scene.get("openpyro_waterfront")
    if waterfront:
        reflection_lights(scene, obj, strip, paths, c)
    aerial = c["kind"] not in FANS + ("Fountain", "Comet") and c["z"] > 0.25
    if aerial and (waterfront or scene.get("openpyro_photographic")):
        # The lead-in and its smoke follow native strip moves. The bright tip
        # meets the burst center at the strip's first frame.
        origin = None if waterfront else (c["x"] - 0.35, c["y"] - 0.22, 0.12)
        up, lead = simulation.ascent(obj.location, c["seed"], origin)
        local = [tuple((Vector(pt) - obj.location) / c["size"]) for pt in up]
        path = simulation.Stroke(
            local,
            [0.58 + 0.31 * math.sin(3.7 * i + c["seed"]) for i in range(65)],
            [0.0] * 65,
            1.0,
            0.112,
            1.0,
        )
        lead_frames = round(lead * scene.render.fps)
        lift = timed_object(
            scene,
            dict(c, kind="Ascent", color="#ffe1a6", end_color="#ff762e"),
            strip,
            [path],
            0.012 / c["size"],
            f"max(0,min(1,1+(frame-begin)/{lead_frames}))",
        )
        lift.parent = obj
        lift["openpyro_layer"] = True
        lift["openpyro_ascent"] = True
        exhaust = bpy.data.lights.new("Platform flash", "POINT")
        exhaust.color = (1.0, 0.43, 0.12)
        exhaust.shadow_soft_size = 0.14
        base = bpy.data.objects.new("Lift impulse", exhaust)
        scene.collection.objects.link(base)
        base.parent = obj
        base.location = local[0]
        base["openpyro_lamp"] = True
        since = f"(frame-begin+{lead_frames})"
        drive(
            exhaust.driver_add("energy").driver,
            scene,
            strip,
            f"46*({since}>=0)*max(0,1-{since}/{0.13 * scene.render.fps:.4f})**2",
        )
        atmosphere.attach(
            scene,
            obj,
            strip,
            mat,
            drive,
            Vector(local[0]),
            Vector((0, 0, 1)),
            advance=lead_frames,
            ground=True,
        )
        for i in (0, 16, 32, 48):
            start, end = Vector(local[i]), Vector(local[i + 16])
            atmosphere.attach(
                scene,
                obj,
                strip,
                mat,
                drive,
                (start + end) * 0.5,
                end - start,
                advance=lead_frames * (1 - (i + 8) / 64),
            )
        # Sparse deposits keep large overlapping shows practical on CPU.
        primaries = [path for path in paths if not path.birth]
        rng = simulation.stream(c["seed"], 88124)
        for stroke in (primaries[0], primaries[len(primaries) // 2]):
            for knot in (12, 30):
                j = knot + rng.randint(-3, 3)
                if j / 64 >= stroke.life:
                    break
                end = min(j + 6, int(stroke.life * 64))
                a, b = Vector(stroke.points[j - 6]), Vector(stroke.points[end])
                atmosphere.attach(
                    scene,
                    obj,
                    strip,
                    mat,
                    drive,
                    (a + b) * 0.5,
                    b - a,
                    j / 64,
                    0.0,
                )
    return obj


def make_layer(scene, c, strip, layer=None):
    if c["kind"] in model.FLAMES:
        if scene.get("openpyro_photographic"):
            return flames.volume(
                scene, c, strip, drive, linear, arrange, smoke_material(), timed_object
            )
        return flames.build(scene, c, strip, drive, linear, arrange)
    if not layer and (
        c["kind"] in simulation.PROFILES or scene.get("openpyro_photographic")
    ):
        return motion_layer(scene, c, strip)
    verts, edges, ages, energy = [], [], [], []
    curves = (
        design.paths(layer, c["seed"])
        if layer
        else strokes(c["kind"], c["seed"], c.get("gravity", 1), c.get("drag", 1))
    )
    preset = particles.PRESETS.get(c["kind"])
    wakes = []
    for i, path in enumerate(curves):
        if (
            c["kind"] in particles.CASCADES + particles.BREAKS
            and i % 77 == 0
            or c["kind"] in FANS
            and i % 13 == 0
            or c["kind"] == "Comet"
            and i == 0
            or c["kind"] in CROWNS
            and i % 48 == 0
        ):
            wakes.append(path)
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
            if c["kind"] in FANS:
                if i % 13:
                    light *= 0.025 + 1.3 * max(0, math.sin(i * 7.3 + j * 2.2)) ** 6
                else:
                    light *= 2.0
            if c["kind"] in CROWNS:
                light *= 0.68
                fade = min(1, max(0, (0.91 + 0.09 * math.sin(i * 23) - t) * 6))
                if c["kind"] == "Brocade Crown":
                    light *= 0.18 + 1.8 * math.sin(i * 29 + j * 1.3) ** 4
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
            if preset:
                gain, fade = particles.emission(
                    c["kind"], i, t, c["seed"], c.get("ember_life", 1)
                )
                light *= gain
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
        "Gold Fan": 0.69,
        "Silver Arches": 0.51,
        "Waterfall Shell": 0.62,
        "Brocade Crown": 0.49,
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
    if preset:
        length = preset[1]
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
        else 0.00135
        if c["kind"] in FANS
        else 0.003,
    )
    compat.set_input(mod, keys["Surface"], m)
    compat.set_input(mod, keys["Haze"], smoke_material())
    compat.set_input(mod, keys["Atmosphere"], False)
    driver = compat.input_driver(mod, keys["Phase"])
    u = "max(0,min(1,(frame-begin)/max(1,span-1)))"
    speed = 2.8 if c["kind"] == "Spider" else 1.45 if c["kind"] == "Kamuro" else 2.15
    if wakes:
        speed = 1.28
    if preset:
        speed = 1.16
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
    flash = 6 if c["kind"] in FANS else 65 if c["kind"] in CROWNS else 155
    drive(
        light.driver_add("energy").driver,
        scene,
        strip,
        f"{flash * c['size'] ** 2}*(frame>=begin+span*{delay})*max(0,(1-(frame-begin)/span)/(1-{delay}))**3",
    )
    if not layer or not layer["delay"]:
        atmosphere.attach(scene, obj, strip, smoke_material(), drive, seed=c["seed"])
        for path in wakes:
            atmosphere.wake(
                scene, obj, strip, smoke_material(), drive, path, length, speed
            )
    return obj


def drop_visual(o):
    for child in list(o.children):
        if child.get("openpyro_smoke"):
            mesh = child.data
            bpy.data.objects.remove(child, do_unlink=True)
            if not mesh.users:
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
    photography.clouds(world, coords, sky)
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
    photography.install(tree, glare, output)
    arrange(tree)
    arrange(world)


def configure(scene, p):
    scene.render.fps = p["fps"]
    scene["openpyro_wind"] = p["wind"]
    scene["openpyro_linger"] = float(p["afterglow"])
    photo = p["view_mode"] == "Photographic"
    scene["smoke_density"] = p["smoke_density"] * (
        0.6 + 0.52 * optics.haze(p) if photo else 1.0
    )
    scene["smoke_drift"] = p["smoke_drift"]
    scene["openpyro_volumes"] = bool(
        p["smoke"] and p["quality"] == "Cinema" and p["smoke_density"] > 0
    )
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
    photography.configure(tree, glare, scene, p)
    for puff in (o for o in scene.objects if o.get("openpyro_smoke")):
        puff.hide_viewport = not scene["openpyro_volumes"]
    offline = p["quality"] == "Cinema" or bpy.app.background
    scene.render.engine = "CYCLES" if offline else scene["openpyro_preview_engine"]
    # Bounded ray marching keeps many overlapping procedural wakes affordable.
    if hasattr(scene.cycles, "volume_biased"):
        scene.cycles.volume_biased = True
    scene.cycles.volume_max_steps = 128
    scene.cycles.samples = 32 if p["quality"] == "Cinema" else 4
    scene.cycles.use_denoising = p["quality"] == "Cinema"
    if photo:
        # Preserve fine emission against the denoised volumetric background.
        scene.cycles.denoising_prefilter = "ACCURATE"
        scene.cycles.filter_width = 1.15
    for obj in scene.objects:
        if obj.get("openpyro_id") or obj.get("openpyro_layer"):
            mod = obj.modifiers.get("Luminous trails")
            if mod:
                socket = mod.node_group.interface.items_tree["Atmosphere"].identifier
                compat.set_input(mod, socket, False)
                drift = mod.node_group.interface.items_tree.get("Drift")
                if drift:
                    compat.set_input(
                        mod,
                        drift.identifier,
                        0.0
                        if obj.get("openpyro_ascent") or "openpyro_embers" in obj
                        else p["wind"],
                    )
                obj.update_tag()
    sky = scene.world.node_tree.nodes["Sky gradient"].color_ramp
    horizon, zenith = {
        "Night": ((0.016, 0.021, 0.047, 1), (0.002, 0.004, 0.014, 1)),
        "Dusk": ((0.20, 0.096, 0.14, 1), (0.024, 0.035, 0.10, 1)),
        "Day": ((0.48, 0.62, 0.75, 1), (0.18, 0.37, 0.68, 1)),
    }[p["environment"]]
    sky.elements[0].color, sky.elements[1].color = photography.atmosphere(
        scene, p, horizon, zenith
    )
    harbor.stage(scene, p["camera"] in ("Harbor", "Waterfront"))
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
    lens = p["lens_mm"] if photo else 0.0
    if (
        previous == p["camera"]
        and scene.get("openpyro_lens", 0.0) == lens
        and (
            previous not in ("Orbit", "Waterfront")
            or scene.get("openpyro_last_end") == scene.frame_end
        )
    ):
        return
    scene["openpyro_lens"] = lens
    scene["openpyro_last_preset"] = p["camera"]
    scene["openpyro_last_end"] = scene.frame_end
    scene.camera = obj
    obj.animation_data_clear()
    if obj.data.get("openpyro_harbor_lens"):
        obj.data.animation_data_clear()
        del obj.data["openpyro_harbor_lens"]
    if p["camera"] in ("Harbor", "Waterfront"):
        obj.data["openpyro_harbor_lens"] = True
        harbor.animate(scene, p["camera"] == "Waterfront", lens)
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
    obj.data.lens = lens or 38
