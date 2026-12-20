"""Editable Blender nodes for optical response. Leave user-owned cameras alone."""

import math

from . import optics


def install(tree, glare, output):
    node = tree.nodes.new
    link = tree.links.new
    rays = node("CompositorNodeGlare")
    rays.name = "Lens diffraction"
    if rays.inputs.get("Type"):
        rays.inputs["Type"].default_value = "Streaks"
    else:
        rays.glare_type = "STREAKS"
    rays.inputs["Threshold"].default_value = 7.0
    rays.inputs["Fade"].default_value = 0.77
    rays.inputs["Color Modulation"].default_value = 0.02
    link(glare.outputs["Image"], rays.inputs["Image"])
    # Compress chroma at saturation without washing out dim peripheral sparks.
    luma = node("CompositorNodeRGBToBW")
    link(rays.outputs[0], luma.inputs[0])
    knee = node("ShaderNodeMath")
    knee.name = "Highlight knee"
    knee.operation = "ADD"
    link(luma.outputs[0], knee.inputs[0])
    blend = node("ShaderNodeMath")
    blend.operation = "DIVIDE"
    link(luma.outputs[0], blend.inputs[0])
    link(knee.outputs[0], blend.inputs[1])
    chroma = node("CompositorNodeHueSat")
    chroma.name = "Highlight chroma"
    link(rays.outputs[0], chroma.inputs["Image"])
    link(blend.outputs[0], chroma.inputs[-1])
    coords = node("CompositorNodeImageCoordinates")
    link(chroma.outputs[0], coords.inputs["Image"])
    grain = node("ShaderNodeTexNoise")
    grain.noise_dimensions = "4D"
    grain.inputs["Scale"].default_value = 1.74
    grain.inputs["Detail"].default_value = 0
    grain.inputs["W"].driver_add("default_value").driver.expression = "frame*1.31"
    link(coords.outputs["Pixel"], grain.inputs["Vector"])
    center = node("ShaderNodeMath")
    center.operation = "SUBTRACT"
    center.inputs[1].default_value = 0.5
    link(grain.outputs[0], center.inputs[0])
    mix = node("ShaderNodeMix")
    mix.name = "Sensor noise"
    mix.data_type = "RGBA"
    mix.blend_type = "ADD"
    link(chroma.outputs[0], mix.inputs[6])
    link(center.outputs[0], mix.inputs[7])
    link(mix.outputs[2], output.inputs["Image"])


def configure(tree, glare, scene, p):
    photo = p["view_mode"] == "Photographic"
    scene.view_settings.exposure = p["exposure"] + (
        math.log2(p["iso"] / 400) if photo else 0
    )
    if not glare or "Sensor noise" not in tree.nodes:
        return
    rays = tree.nodes["Lens diffraction"]
    rays.mute = not photo or not p["diffraction"]
    rays.inputs["Strength"].default_value = p["diffraction"] * 0.22
    chroma = tree.nodes["Highlight chroma"]
    chroma.mute = not photo
    chroma.inputs["Saturation"].default_value = p["highlight_color"]
    tree.nodes["Highlight knee"].inputs[1].default_value = 2 ** (p["latitude"] - 3)
    noise = tree.nodes["Sensor noise"]
    noise.mute = not photo or not p["grain"]
    noise.inputs[0].default_value = p["grain"] * 0.009
    warmth = p["halation"] if photo else 0.0
    glare.inputs["Size"].default_value = 0.12 + 0.20 * warmth
    glare.inputs["Tint"].default_value = (
        1.0,
        1.0 - 0.27 * warmth,
        1.0 - 0.41 * warmth,
        1.0,
    )
    glare.inputs["Clamp"].default_value = True
    glare.inputs["Maximum"].default_value = 2 ** p["latitude"] if photo else 32.0


def clouds(world, coords, sky):
    node = world.nodes.new
    link = world.links.new
    noise = node("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    noise.inputs["Scale"].default_value = 6.0
    noise.inputs["Detail"].default_value = 5.0
    noise.inputs["W"].driver_add("default_value").driver.expression = "frame*.0017"
    link(coords.outputs["Generated"], noise.inputs["Vector"])
    contrast = node("ShaderNodeMapRange")
    contrast.inputs["From Min"].default_value = 0.32
    contrast.inputs["From Max"].default_value = 0.77
    contrast.inputs["To Min"].default_value = 0.35
    contrast.inputs["To Max"].default_value = 1.85
    link(noise.outputs["Fac"], contrast.inputs["Value"])
    layer = node("ShaderNodeMixRGB")
    layer.name = "Urban cloud cover"
    layer.blend_type = "MULTIPLY"
    link(sky.outputs["Color"], layer.inputs[1])
    link(contrast.outputs[0], layer.inputs[2])
    link(layer.outputs[0], world.nodes["Background"].inputs["Color"])


def atmosphere(scene, p, horizon, zenith):
    photo = p["view_mode"] == "Photographic"
    layer = scene.world.node_tree.nodes.get("Urban cloud cover")
    if layer:
        layer.inputs[0].default_value = p["cloud_cover"] if photo else 0.0
    if not photo:
        return horizon, zenith
    haze = optics.haze(p)
    if p["environment"] == "Night":
        lift = p["sky_glow"] * haze
        horizon = (0.007 + 0.031 * lift, 0.012 + 0.028 * lift, 0.028 + 0.017 * lift, 1)
        zenith = (0.001, 0.002, 0.005 + 0.004 * lift, 1)
    return horizon, zenith
