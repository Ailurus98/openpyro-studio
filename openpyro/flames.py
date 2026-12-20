"""Frame-addressable animated flame meshes for virtual stage rehearsals."""

import math
from random import Random

import bpy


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
