"""Frame-addressable animated flame meshes for virtual stage rehearsals."""

import math
from random import Random

import bpy
import numpy as np
from mathutils import Vector

from . import atmosphere, combustion, physics, simulation


def volume(scene, cue, strip, drive, linear, arrange, smoke, timed_object):
    """Closed domain with advected procedural fire. Only the gas emits."""
    mesh = bpy.data.meshes.new("Jet domain")
    mesh.from_pydata(
        [(x, y, z) for z in (0, 1.4) for y in (-1.6, 1.6) for x in (-1.6, 1.6)],
        [],
        [
            (0, 2, 3, 1),
            (4, 5, 7, 6),
            (0, 1, 5, 4),
            (2, 6, 7, 3),
            (0, 4, 6, 2),
            (1, 3, 7, 5),
        ],
    )
    obj = bpy.data.objects.new(cue["kind"], mesh)
    obj["openpyro_id"] = cue["id"]
    obj["openpyro_flame_volume"] = True
    scene.collection.objects.link(obj)
    obj.location = tuple(cue[k] for k in "xyz")
    obj.scale = (cue["width"], cue["width"], cue["size"])
    obj.display_type = "WIRE"
    drive(
        obj.driver_add("hide_render").driver,
        scene,
        strip,
        "frame < begin or frame >= begin+span",
    )
    seed = cue["seed"]
    states = [combustion.jet(cue["kind"], seed, i / 64) for i in range(65)]

    def envelope(fc, values):
        # Sample the shared gas envelope in strip time. Native strip trims,
        # copies and backward seeks work with no frame-change callback.
        drive(fc.driver, scene, strip, "-1 if frame<begin else (frame-begin)*64/span")
        for modifier in list(fc.modifiers):
            fc.modifiers.remove(modifier)
        fc.keyframe_points.add(66)
        for i, (key, val) in enumerate(zip(fc.keyframe_points, [0.0, *values])):
            key.co = (i - 1, float(val))
            key.interpolation = "LINEAR"
        fc.extrapolation = "CONSTANT"
        fc.update()

    mat = bpy.data.materials.new("OpenPyro | Combustion")
    mat.use_nodes = True
    mesh.materials.append(mat)
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    nodes.clear()

    def calc(operation, a, b, clamp=False):
        n = nodes.new("ShaderNodeMath")
        n.operation = operation
        n.use_clamp = clamp
        for value, socket in zip((a, b), n.inputs):
            if isinstance(value, (float, int)):
                socket.default_value = value
            else:
                link(value, socket)
        return n.outputs[0]

    channels = []
    for name, values in zip(combustion.Jet._fields, zip(*states)):
        n = nodes.new("ShaderNodeValue")
        n.label = name.title()
        envelope(n.outputs[0].driver_add("default_value"), values)
        channels.append(n.outputs[0])
    front, base, fuel, flash = channels
    coordinates = nodes.new("ShaderNodeTexCoord").outputs["Object"]
    split = nodes.new("ShaderNodeSeparateXYZ")
    link(coordinates, split.inputs[0])
    height = split.outputs[2]
    flow = nodes.new("ShaderNodeMapping")
    flow.label = "Updraft"
    link(coordinates, flow.inputs[0])
    cfg = physics.options(cue["kind"])
    flow.inputs["Scale"].default_value = (1.6, 1.6, 5.2 * cfg["scale"])
    drive(
        flow.inputs["Location"].driver_add("default_value", 2).driver,
        scene,
        strip,
        f"{seed % 91} - (frame-begin)*{6.4 + 1.4 * cfg['buoyancy']}/span",
    )

    def eddy(vector, scale, detail):
        n = nodes.new("ShaderNodeTexNoise")
        n.noise_dimensions = "4D"
        link(vector, n.inputs["Vector"])
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = 0.62
        n.inputs["Distortion"].default_value = 0.24
        drive(
            n.inputs["W"].driver_add("default_value").driver,
            scene,
            strip,
            f"{seed % 79}+{0.85 + scale * 0.69}*(frame-begin)/span",
        )
        return n

    large = eddy(flow.outputs[0], 0.89, 2)
    warp = nodes.new("ShaderNodeVectorMath")
    warp.operation = "SUBTRACT"
    link(large.outputs["Color"], warp.inputs[0])
    warp.inputs[1].default_value = (0.5, 0.5, 0.5)
    amplitude = nodes.new("ShaderNodeVectorMath")
    amplitude.operation = "SCALE"
    link(warp.outputs[0], amplitude.inputs[0])
    gust = scene["openpyro_turbulence"] * cfg["jet_turbulence"]
    link(
        calc("ADD", 0.35, calc("MULTIPLY", height, 2.7 * gust)),
        amplitude.inputs["Scale"],
    )
    warped = nodes.new("ShaderNodeVectorMath")
    warped.operation = "ADD"
    link(amplitude.outputs[0], warped.inputs[0])
    link(coordinates, warped.inputs[1])
    radial = nodes.new("ShaderNodeVectorMath")
    radial.operation = "MULTIPLY"
    link(warped.outputs[0], radial.inputs[0])
    radial.inputs[1].default_value = (1, 1, 0)
    radius = nodes.new("ShaderNodeVectorMath")
    radius.operation = "LENGTH"
    link(radial.outputs[0], radius.inputs[0])
    folded = nodes.new("ShaderNodeVectorMath")
    folded.operation = "ADD"
    link(flow.outputs[0], folded.inputs[0])
    link(amplitude.outputs[0], folded.inputs[1])
    fine = eddy(folded.outputs[0], 2.6, 4.5)
    detail = calc("SUBTRACT", fine.outputs["Fac"], 0.5)
    plume = calc("SUBTRACT", large.outputs["Fac"], 0.5)
    variation = calc(
        "ADD", calc("MULTIPLY", detail, 1.14), calc("MULTIPLY", plume, 0.87)
    )
    tear = eddy(folded.outputs[0], 6.2, 2.2)
    micro = eddy(folded.outputs[0], 13.5, 1.2)
    strain = calc(
        "ADD",
        calc("MULTIPLY", calc("SUBTRACT", tear.outputs["Fac"], 0.5), 0.83),
        calc("MULTIPLY", calc("SUBTRACT", micro.outputs["Fac"], 0.5), 0.48),
    )
    variation = calc("ADD", variation, calc("MULTIPLY", strain, cfg["breakup"]))
    spread = calc("MULTIPLY", height, 4.8, True)
    taper = calc("SUBTRACT", 1, calc("MULTIPLY", height, 0.81), True)
    width = 0.59 if cue["kind"] == "Flame Column" else 0.79
    edge = calc("ADD", 0.12, calc("MULTIPLY", width, calc("MULTIPLY", spread, taper)))
    depth = calc("SUBTRACT", calc("ADD", edge, variation), radius.outputs["Value"])
    tip = calc("ADD", calc("SUBTRACT", front, height), variation)
    root = calc("ADD", calc("SUBTRACT", height, base), calc("MULTIPLY", detail, 0.6))
    body = calc("MINIMUM", depth, calc("MINIMUM", tip, calc("ADD", root, 0.09)))
    fill = calc("MULTIPLY", fuel, calc("MULTIPLY", body, 5, True))
    dilution = calc("MULTIPLY", radius.outputs["Value"], 0.23)
    age = calc("MULTIPLY", height, calc("ADD", 0.42, calc("MULTIPLY", height, 0.28)))
    progress = calc("SUBTRACT", calc("ADD", age, dilution), strain, True)
    remaining = calc("SUBTRACT", 1, progress, True)
    reaction = calc("MULTIPLY", remaining, 1.55, True)
    # Pinch off cold islands inside the gas, independent of the outer edge.
    pocket = calc("ADD", 0.81, calc("MULTIPLY", strain, 2.6 * cfg["breakup"]), True)
    fill = calc("MULTIPLY", fill, calc("MULTIPLY", reaction, pocket))
    heat = calc(
        "ADD",
        calc("SUBTRACT", reaction, calc("MULTIPLY", age, 0.52 * cfg["cooling"])),
        variation,
        True,
    )
    palette = nodes.new("ShaderNodeValToRGB")
    link(heat, palette.inputs[0])
    ramp = palette.color_ramp
    ramp.elements[0].color = linear("#a91d03")
    ramp.elements[1].color = linear("#fffdeb")
    for pos, color in (
        (0.36, cue["end_color"]),
        (0.73, cue["color"]),
        (0.91, "#fff2a0"),
    ):
        ramp.elements.new(pos).color = linear(color)
    emission = nodes.new("ShaderNodeEmission")
    link(palette.outputs[0], emission.inputs["Color"])
    power = calc("ADD", calc("MULTIPLY", heat, heat), flash)
    gain = calc("ADD", 0.68, calc("MULTIPLY", power, 23.0))
    link(calc("MULTIPLY", fill, gain), emission.inputs["Strength"])
    absorption = nodes.new("ShaderNodeVolumeAbsorption")
    absorption.inputs["Color"].default_value = (0.17, 0.06, 0.02, 1)
    link(calc("MULTIPLY", fill, 2.4), absorption.inputs["Density"])
    shader = nodes.new("ShaderNodeAddShader")
    link(emission.outputs[0], shader.inputs[0])
    link(absorption.outputs[0], shader.inputs[1])
    link(shader.outputs[0], nodes.new("ShaderNodeOutputMaterial").inputs["Volume"])
    arrange(mat.node_tree)

    light = bpy.data.lights.new("Jet spill", "POINT")
    light.color = linear(cue["color"])[:3]
    light.shadow_soft_size = 0.35
    lamp = bpy.data.objects.new("Jet illumination", light)
    lamp["openpyro_lamp"] = True
    scene.collection.objects.link(lamp)
    lamp.parent = obj
    envelope(
        lamp.driver_add("location", 2),
        [v.base + 0.29 * (v.front - v.base) for v in states],
    )
    envelope(
        light.driver_add("energy"),
        [
            243
            * cue["size"]
            * (v.fuel * max(0, v.front - v.base) ** 0.62 + 2 * v.flash)
            for v in states
        ],
    )
    for birth, x, y, h, velocity, soot in combustion.exhaust(cue, scene.render.fps, 4):
        atmosphere.attach(
            scene,
            obj,
            strip,
            smoke,
            drive,
            Vector((x, y, h)),
            Vector((0, 0, 0.24 * velocity)),
            birth,
            strength=soot,
        )
    count = round(220 * scene["openpyro_ember_density"] * cfg["fragmentation"])
    tracks, births, spans, strengths = combustion.jet_cache(
        cue,
        scene.render.fps,
        scene["openpyro_wind"],
        scene["openpyro_turbulence"],
        count,
    )
    obj["openpyro_embers"] = len(tracks)
    if len(tracks):
        t = np.linspace(0, 1, 65)
        paths = []
        for xyz, birth, span, strength in zip(tracks, births, spans, strengths):
            cool = np.clip((t - birth) / span, 0, 1)
            energy = (
                (t > birth)
                * strength**2
                * (1 - cool) ** 2
                * np.clip((1 - t) * 10, 0, 1)
            )
            paths.append(simulation.Stroke(xyz, energy, cool, 0.7, 0.014, 1))
        grains = timed_object(
            scene,
            cue,
            strip,
            paths,
            0.00145,
            "min(1,max(0,(frame-begin)/span))",
        )
        grains["openpyro_layer"] = True
        grains.parent = obj
    return obj


def build(scene, cue, strip, drive, linear, arrange):
    rng = Random(cue["seed"])
    vertices, faces, temperatures = [], [], []
    # Separate lobes keep the silhouette three-dimensional from every camera.
    sides, levels = 14, 36
    for strand in range(15):
        angle = strand * math.tau / 14
        core = strand == 0
        height = 1 if core else rng.uniform(0.42, 1)
        bend = 0 if core else rng.uniform(0.24, 0.55)
        phase = rng.uniform(0, math.tau)
        origin = len(vertices)
        for row in range(levels + 1):
            u = row / levels
            z = u * height
            reach = bend * (0.28 + u**0.65)
            width = (
                (0.26 if core else 0.14)
                * (0.52 + math.sin(u * math.pi) ** 0.65)
                * (1 - u) ** 0.63
            )
            for side in range(sides):
                theta = side * math.tau / sides
                radius = width * (1 + 0.14 * math.sin(3 * theta + phase + u * 17))
                x = math.cos(angle) * reach + math.sin(phase + u * 11) * u * 0.13
                y = math.sin(angle) * reach + math.cos(phase + u * 9) * u * 0.12
                vertices.append(
                    (x + radius * math.cos(theta), y + radius * math.sin(theta), z)
                )
                temperatures.append(
                    max(0, (1 - u**1.5) * (1 if core else rng.uniform(0.32, 0.8)))
                )
                if row:
                    a = origin + (row - 1) * sides + side
                    b = origin + (row - 1) * sides + (side + 1) % sides
                    faces.append((a, b, b + sides, a + sides))
    mesh = bpy.data.meshes.new("Flame tongues")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    mesh.attributes.new("pyro_warmth", "FLOAT", "POINT").data.foreach_set(
        "value", temperatures
    )
    obj = bpy.data.objects.new(cue["kind"], mesh)
    scene.collection.objects.link(obj)
    obj["openpyro_id"] = cue["id"]
    obj.location = (cue["x"], cue["y"], cue["z"])
    obj.scale = (cue["width"], cue["width"], cue["size"])
    obj.shape_key_add(name="Basis")
    for k in range(2):
        key = obj.shape_key_add(name="Convection " + str(k + 1))
        key.slider_min = -1
        for i, (x, y, z) in enumerate(vertices):
            phase = z * 14 + 2 * k + 1.8 * (i // ((levels + 1) * sides))
            key.data[i].co = (
                x + 0.16 * z * math.cos(phase),
                y + 0.16 * z * math.sin(phase),
                z + 0.12 * z * math.cos(phase * 0.41),
            )
        key.driver_add(
            "value"
        ).driver.expression = f"sin(frame*{0.57 + k * 0.32}+{rng.random() * 6})"
    active = "(frame>=begin and frame<begin+span)"
    age = "((frame-begin+0.5)/span)"
    envelope = f"max(0,min(1,{age}*6,(1-{age})*4))"
    if cue["kind"] == "Flame Burst":
        envelope = f"max(0,min(1,{age}*5,(1-{age})*1.42))"
    drive(
        obj.driver_add("scale", 2).driver,
        scene,
        strip,
        f"{cue['size']}*{envelope}*(.97+.03*sin(frame*1.7))",
    )
    group = obj.vertex_groups.new(name="Visible interval")
    group.add(list(range(len(vertices))), 1.0, "REPLACE")
    gate = obj.modifiers.new("Cue visibility", "MASK")
    gate.vertex_group = group.name
    drive(gate.driver_add("invert_vertex_group").driver, scene, strip, f"1-{active}")

    mat = bpy.data.materials.new("OpenPyro • turbulent flame")
    mat.use_nodes = True
    mat.diffuse_color = linear(cue["color"])
    mesh.materials.append(mat)
    tree = mat.node_tree
    tree.nodes.clear()
    node, link = tree.nodes.new, tree.links.new
    heat = node("ShaderNodeAttribute")
    heat.attribute_name = "pyro_warmth"
    colors = node("ShaderNodeValToRGB")
    ramp = colors.color_ramp
    ramp.elements[0].color = linear(cue["color"])
    ramp.elements.new(0.57).color = linear(cue["end_color"])
    ramp.elements[-1].color = (1, 0.94, 0.67, 1)

    coord = node("ShaderNodeTexCoord")
    noise = node("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    noise.inputs["W"].driver_add(
        "default_value"
    ).driver.expression = f"frame*.119+{rng.random() * 9}"
    noise.inputs["Scale"].default_value = 5
    # Advect stretched noise upward while the smaller eddies evolve independently.
    flow = node("ShaderNodeMapping")
    flow.inputs["Scale"].default_value = (1.45, 1.45, 0.92)
    flow.inputs["Location"].driver_add(
        "default_value", 2
    ).driver.expression = f"-frame*{1.42 / scene.render.fps}"
    link(coord.outputs["Generated"], flow.inputs["Vector"])
    noise.inputs["Detail"].default_value = 4.5
    noise.inputs["Distortion"].default_value = 0.48
    link(flow.outputs[0], noise.inputs["Vector"])
    turbulent = node("ShaderNodeMapRange")
    turbulent.inputs["From Min"].default_value = 0.31
    turbulent.inputs["From Max"].default_value = 0.68
    link(noise.outputs["Fac"], turbulent.inputs[0])
    mix = node("ShaderNodeMath")
    mix.operation = "MULTIPLY"
    link(heat.outputs["Fac"], mix.inputs[0])
    link(turbulent.outputs[0], mix.inputs[1])
    link(mix.outputs[0], colors.inputs[0])
    alpha = node("ShaderNodeMapRange")
    alpha.inputs["From Min"].default_value = 0.08
    alpha.inputs["From Max"].default_value = 0.48
    link(mix.outputs[0], alpha.inputs["Value"])
    emission = node("ShaderNodeEmission")
    link(colors.outputs[0], emission.inputs["Color"])
    # Thin translucent edges, bright overlapping cores.
    radiance = node("ShaderNodeMath")
    radiance.operation = "MULTIPLY_ADD"
    radiance.inputs[1].default_value = 10
    radiance.inputs[2].default_value = 0.55
    link(mix.outputs[0], radiance.inputs[0])
    link(radiance.outputs[0], emission.inputs["Strength"])
    blend = node("ShaderNodeMixShader")
    opacity = node("ShaderNodeMath")
    opacity.operation = "MULTIPLY"
    opacity.inputs[1].default_value = 0.52
    link(alpha.outputs[0], opacity.inputs[0])
    link(opacity.outputs[0], blend.inputs[0])
    link(node("ShaderNodeBsdfTransparent").outputs[0], blend.inputs[1])
    link(emission.outputs[0], blend.inputs[2])
    link(blend.outputs[0], node("ShaderNodeOutputMaterial").inputs["Surface"])
    arrange(tree)
    light = bpy.data.lights.new("Flame spill", "POINT")
    light.color = linear(cue["color"])[:3]
    light.shadow_soft_size = 0.7
    light.use_shadow = True
    lamp = bpy.data.objects.new("Stage glow", light)
    lamp["openpyro_lamp"] = True
    scene.collection.objects.link(lamp)
    lamp.parent = obj
    lamp.location = (0, 0, 0.24)
    drive(
        light.driver_add("energy").driver,
        scene,
        strip,
        f"{195 * cue['size']}*{envelope}*(1+.09*sin(frame*1.4))",
    )
    return obj
