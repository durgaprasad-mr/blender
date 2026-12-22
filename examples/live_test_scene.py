"""Live-test desk scene, sent through the Blender MCP execute_code_headless tool.

Photoreal pass: real CC0 PBR textures + indoor HDRI when the asset folder is
present, procedural fallback for every surface when it is not, a detailed
laptop with an in-script code-editor screen texture, individual plant leaves,
window daylight plus a warm desk lamp.

Optional CC0 assets (Poly Haven, CC0 1.0, https://polyhaven.com/license):
wood_floor, oak_veneer_01, poly_wool_herringbone, rough_linen,
white_plaster_02 (textures) and small_empty_room_1 (HDRI), downloaded to
~/workspace/tools/blender-assets/ (outside the repo); point BLENDER_ASSET_DIR
at that folder to use them. Settings come from environment variables
(LIVE_TEST_MODE, LIVE_TEST_ENGINE, LIVE_TEST_OUT_DIR, BLENDER_ASSET_DIR,
LIVE_TEST_USE_HDRI, LIVE_TEST_FRAMES) with defaults matching the photoreal
render in the README, or from dunder globals (__MODE__, __ENGINE__,
__OUT_DIR__, __ASSET_DIR__, __USE_HDRI__, __FRAMES__, __STILL_SETTINGS__,
__GIF_SETTINGS__, __RENDER_PATH__, __BLEND_PATH__) injected by a driver
that execs this file. MODE is "still", "orbit", "bench" (one benchmark
frame) or "test" (three angle checks).
"""

import math
import os
import random

import bpy
import numpy as np
from mathutils import Vector

_G = globals()
MODE = str(_G.get("__MODE__") or os.environ.get("LIVE_TEST_MODE", "still"))
ENGINE = str(_G.get("__ENGINE__") or os.environ.get("LIVE_TEST_ENGINE", "CYCLES"))
OUT_DIR = str(
    _G.get("__OUT_DIR__")
    or os.environ.get("LIVE_TEST_OUT_DIR")
    or os.path.join(os.getcwd(), "examples")
)
ASSET_DIR = str(_G.get("__ASSET_DIR__") or os.environ.get("BLENDER_ASSET_DIR", ""))
USE_HDRI = bool(
    _G.get(
        "__USE_HDRI__",
        os.environ.get("LIVE_TEST_USE_HDRI", "1").lower() not in ("0", "false", "no"),
    )
)
FRAMES = int(_G.get("__FRAMES__") or os.environ.get("LIVE_TEST_FRAMES", "24"))
STILL_W, STILL_H, STILL_SAMPLES, STILL_THRESHOLD = _G.get(
    "__STILL_SETTINGS__", (1280, 960, 64, 0.025)
)
GIF_W, GIF_H, GIF_SAMPLES, GIF_THRESHOLD = _G.get(
    "__GIF_SETTINGS__", (560, 420, 12, 0.06)
)
RENDER_PATH = str(
    _G.get("__RENDER_PATH__") or os.path.join(OUT_DIR, "live-test-render.png")
)
BLEND_PATH = str(_G.get("__BLEND_PATH__") or os.path.join(OUT_DIR, "live-test.blend"))

random.seed(20261222)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


# ---------------------------------------------------------------- materials
def _principled(mat):
    return mat.node_tree.nodes["Principled BSDF"]


def material(name, color, roughness=0.8, metallic=0.0, emission=None, strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = _principled(mat)
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None:
        for key in ("Emission Color", "Emission"):
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = (*emission, 1)
                break
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def _node(mat, kind, x, y):
    node = mat.node_tree.nodes.new(kind)
    node.location = (x, y)
    return node


def add_grain(mat, dark, light, scale=6.0, bump=0.25, detail=5.0, rough_var=0.15):
    """Noise-driven colour variation + bump so flat colours read as a surface."""
    nt = mat.node_tree
    bsdf = _principled(mat)
    coord = _node(mat, "ShaderNodeTexCoord", -900, 0)
    mapping = _node(mat, "ShaderNodeMapping", -720, 0)
    mapping.inputs["Scale"].default_value = (scale, scale, scale)
    noise = _node(mat, "ShaderNodeTexNoise", -540, 0)
    noise.inputs["Scale"].default_value = 5.0
    noise.inputs["Detail"].default_value = detail
    noise.inputs["Roughness"].default_value = 0.7
    ramp = _node(mat, "ShaderNodeValToRGB", -320, 120)
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (*light, 1)
    bump_node = _node(mat, "ShaderNodeBump", -320, -160)
    bump_node.inputs["Strength"].default_value = bump
    bump_node.inputs["Distance"].default_value = 0.02
    nt.links.new(coord.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump_node.inputs["Height"])
    nt.links.new(bump_node.outputs["Normal"], bsdf.inputs["Normal"])
    if rough_var:
        rramp = _node(mat, "ShaderNodeValToRGB", -320, -340)
        base = bsdf.inputs["Roughness"].default_value
        rramp.color_ramp.elements[0].color = (base - rough_var,) * 3 + (1,)
        rramp.color_ramp.elements[1].color = (base + rough_var,) * 3 + (1,)
        nt.links.new(noise.outputs["Fac"], rramp.inputs["Fac"])
        nt.links.new(rramp.outputs["Color"], bsdf.inputs["Roughness"])
    return mat


def wood_material(name, dark, light, scale=3.0, roughness=0.55):
    """Wave-texture grain distorted by noise: desk top, floor planks, chair."""
    mat = material(name, light, roughness)
    nt = mat.node_tree
    bsdf = _principled(mat)
    coord = _node(mat, "ShaderNodeTexCoord", -980, 0)
    mapping = _node(mat, "ShaderNodeMapping", -800, 0)
    mapping.inputs["Scale"].default_value = (scale, scale * 0.35, scale)
    noise = _node(mat, "ShaderNodeTexNoise", -800, -300)
    noise.inputs["Scale"].default_value = 2.2
    noise.inputs["Detail"].default_value = 4.0
    wave = _node(mat, "ShaderNodeTexWave", -560, 0)
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y"
    wave.inputs["Scale"].default_value = 1.1
    wave.inputs["Distortion"].default_value = 3.5
    wave.inputs["Detail"].default_value = 3.0
    wave.inputs["Detail Scale"].default_value = 2.0
    ramp = _node(mat, "ShaderNodeValToRGB", -320, 120)
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (*light, 1)
    bump_node = _node(mat, "ShaderNodeBump", -320, -160)
    bump_node.inputs["Strength"].default_value = 0.12
    bump_node.inputs["Distance"].default_value = 0.015
    nt.links.new(coord.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], wave.inputs["Distortion"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(wave.outputs["Fac"], bump_node.inputs["Height"])
    nt.links.new(bump_node.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def pbr_material(name, asset, res, scale, tint=(1, 1, 1), luminance=False,
                 normal_strength=0.7, rotation_z=0.0, roughness_scale=1.0,
                 sheen=0.0):
    """Real CC0 PBR set from ASSET_DIR (box projection, world-scale mapping).

    Returns None when the maps are absent so callers keep the procedural
    fallback. luminance=True recolours the diffuse through its brightness,
    for fabrics whose scanned colour is not the scene colour.
    """
    paths = {}
    for mp in ("diffuse", "rough", "nor_gl"):
        path = os.path.join(ASSET_DIR, f"{asset}_{mp}_{res}.jpg")
        if not os.path.isfile(path):
            print(f"PBR fallback (missing {path}) for {name}")
            return None
        paths[mp] = path
    mat = material(name, tint, 0.8)
    nt = mat.node_tree
    bsdf = _principled(mat)
    if sheen and "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = sheen
        if "Sheen Roughness" in bsdf.inputs:
            bsdf.inputs["Sheen Roughness"].default_value = 0.55
        for key in ("Sheen Color", "Sheen"):
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = (*tint, 1)
                break
    coord = _node(mat, "ShaderNodeTexCoord", -1100, 0)
    mapping = _node(mat, "ShaderNodeMapping", -920, 0)
    mapping.inputs["Scale"].default_value = (scale, scale, scale)
    mapping.inputs["Rotation"].default_value = (0, 0, rotation_z)
    nt.links.new(coord.outputs["Object"], mapping.inputs["Vector"])

    def image_node(mp, y, non_color):
        tex = _node(mat, "ShaderNodeTexImage", -700, y)
        tex.image = bpy.data.images.load(paths[mp])
        tex.projection = "BOX"
        tex.projection_blend = 0.25
        if non_color:
            tex.image.colorspace_settings.name = "Non-Color"
        nt.links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
        return tex

    diffuse = image_node("diffuse", 160, False)
    colour_out = diffuse.outputs["Color"]
    if luminance:
        bw = _node(mat, "ShaderNodeRGBToBW", -560, 260)
        nt.links.new(colour_out, bw.inputs["Color"])
        # Compress scanned contrast so walls/fabric do not read dirty/grey.
        remap = _node(mat, "ShaderNodeMapRange", -420, 260)
        remap.inputs["From Min"].default_value = 0.18
        remap.inputs["From Max"].default_value = 0.82
        remap.inputs["To Min"].default_value = 0.52
        remap.inputs["To Max"].default_value = 1.02
        remap.clamp = True
        nt.links.new(bw.outputs["Val"], remap.inputs["Value"])
        colour_out = remap.outputs["Result"]
    mix = _node(mat, "ShaderNodeMixRGB", -300, 160)
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    mix.inputs[2].default_value = (*tint, 1)
    nt.links.new(colour_out, mix.inputs[1])
    nt.links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])

    rough = image_node("rough", -60, True)
    if roughness_scale != 1.0:
        mul = _node(mat, "ShaderNodeMath", -480, -60)
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = roughness_scale
        mul.use_clamp = True
        nt.links.new(rough.outputs["Color"], mul.inputs[0])
        nt.links.new(mul.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        nt.links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])

    normal_tex = image_node("nor_gl", -300, True)
    normal_map = _node(mat, "ShaderNodeNormalMap", -300, -300)
    normal_map.inputs["Strength"].default_value = normal_strength
    nt.links.new(normal_tex.outputs["Color"], normal_map.inputs["Color"])
    nt.links.new(normal_map.outputs["Normal"], bsdf.inputs["Normal"])
    print(f"PBR {name}: {asset} {res} scale {scale}")
    return mat


# Palette: warm neutrals, one sage accent, no blue/purple.
wall_mat = pbr_material("Wall plaster PBR", "white_plaster_02", "1k", 0.45,
                        tint=(1.04, 0.95, 0.83), luminance=True,
                        normal_strength=0.35) or add_grain(
    material("Wall plaster", (0.72, 0.68, 0.59), 0.96),
    (0.66, 0.62, 0.53), (0.78, 0.74, 0.66), scale=2.5, bump=0.18)
# Oak grain runs along the desk length (texture grain is vertical: rotate 90°).
desk_wood = pbr_material("Desk oak PBR", "oak_veneer_01", "2k", 0.55,
                         tint=(0.92, 0.84, 0.74), rotation_z=math.radians(90),
                         normal_strength=0.45) or wood_material(
    "Desk oak", (0.20, 0.115, 0.05), (0.36, 0.22, 0.105), scale=1.6)
# One real plank floor (seams/grain in the scan) instead of 38 fake planks.
floor_mat = pbr_material("Wood floor PBR", "wood_floor", "2k", 0.36,
                         tint=(1.05, 0.98, 0.90), rotation_z=math.radians(90),
                         normal_strength=0.55) or wood_material(
    "Floor planks", (0.14, 0.08, 0.04), (0.34, 0.21, 0.11), scale=1.4,
    roughness=0.62)
dark_metal = material("Powder-coated steel", (0.045, 0.045, 0.048), 0.42, metallic=0.85)
alu = material("Laptop aluminium", (0.42, 0.43, 0.44), 0.34, metallic=0.9)
key_mat = material("Keycaps", (0.03, 0.03, 0.032), 0.5)
cream = pbr_material("Cream linen PBR", "rough_linen", "1k", 2.2,
                     tint=(1.12, 1.00, 0.82), luminance=True,
                     normal_strength=0.5, sheen=0.25) or add_grain(
    material("Cream cloth", (0.76, 0.70, 0.58), 0.95),
    (0.70, 0.64, 0.52), (0.82, 0.76, 0.64), scale=14, bump=0.5)
sage_fabric = pbr_material("Sage wool PBR", "poly_wool_herringbone", "1k", 3.2,
                           tint=(0.20, 0.42, 0.20), luminance=True,
                           normal_strength=0.65, sheen=0.45) or add_grain(
    material("Sage fabric", (0.11, 0.19, 0.11), 0.98),
    (0.08, 0.15, 0.08), (0.16, 0.25, 0.15), scale=16, bump=0.55)
rug_mat = pbr_material("Rug wool PBR", "poly_wool_herringbone", "1k", 1.1,
                       tint=(0.86, 0.68, 0.48), luminance=True,
                       normal_strength=0.8, sheen=0.35) or add_grain(
    material("Rug wool", (0.44, 0.37, 0.27), 1.0),
    (0.22, 0.17, 0.11), (0.38, 0.31, 0.22), scale=22, bump=0.8)
rug_border = pbr_material("Rug border PBR", "poly_wool_herringbone", "1k", 1.1,
                          tint=(0.58, 0.44, 0.30), luminance=True,
                          normal_strength=0.8, sheen=0.3) or add_grain(
    material("Rug border", (0.30, 0.24, 0.16), 1.0),
    (0.24, 0.19, 0.12), (0.37, 0.30, 0.20), scale=22, bump=0.8)
terra = add_grain(material("Terracotta", (0.40, 0.14, 0.065), 0.9),
                  (0.32, 0.105, 0.045), (0.48, 0.18, 0.085), scale=5, bump=0.4)
ceramic = material("Glazed ceramic", (0.45, 0.16, 0.075), 0.16)
coffee_mat = material("Coffee", (0.05, 0.025, 0.012), 0.08)
pages_mat = add_grain(material("Book pages", (0.80, 0.76, 0.66), 0.95),
                      (0.70, 0.65, 0.54), (0.86, 0.83, 0.74), scale=30, bump=0.3)
soil_mat = add_grain(material("Soil", (0.05, 0.035, 0.02), 1.0),
                     (0.03, 0.02, 0.012), (0.09, 0.065, 0.04), scale=18, bump=0.9)
stem_mat = material("Stems", (0.08, 0.13, 0.05), 0.9)
leaf_mats = []
for i, c in enumerate([(0.045, 0.14, 0.035), (0.07, 0.19, 0.05), (0.03, 0.10, 0.028)]):
    leaf = add_grain(material(f"Leaf {i}", c, 0.55), tuple(v * 0.55 for v in c),
                     tuple(min(1, v * 1.6) for v in c), scale=6, bump=0.45)
    bsdf = _principled(leaf)  # translucent backlit leaves, waxy sheen
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.18
        bsdf.inputs["Subsurface Radius"].default_value = (0.08, 0.22, 0.05)
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.65
    leaf_mats.append(leaf)
shade_mat = pbr_material("Lamp shade linen PBR", "rough_linen", "1k", 2.6,
                         tint=(1.22, 1.05, 0.80), luminance=True,
                         normal_strength=0.45, sheen=0.3)
if shade_mat is None:
    shade_mat = add_grain(
        material("Lamp shade linen", (0.90, 0.80, 0.62), 0.95,
                 emission=(1.0, 0.72, 0.40), strength=0.85),
        (0.82, 0.71, 0.52), (0.96, 0.87, 0.70), scale=18, bump=0.4)
else:
    _bsdf = _principled(shade_mat)
    for _key in ("Emission Color", "Emission"):
        if _key in _bsdf.inputs:
            _bsdf.inputs[_key].default_value = (1.0, 0.72, 0.40, 1)
            break
    if "Emission Strength" in _bsdf.inputs:
        _bsdf.inputs["Emission Strength"].default_value = 0.55
window_mat = material("Daylight pane", (0.98, 0.95, 0.88), 0.9,
                      emission=(1.0, 0.96, 0.88), strength=1.05)
glass_mat = material("Phone glass", (0.02, 0.025, 0.03), 0.08, metallic=0.4)


# ---------------------------------------------------------------- geometry
def box(name, location, scale, mat, bevel=0.0, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(location=location, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        mod = obj.modifiers.new("Soft edges", "BEVEL")
        mod.width = bevel
        mod.segments = 3
    if mat:
        obj.data.materials.append(mat)
    return obj


def cylinder(name, location, radius, depth, mat, rotation=(0, 0, 0), vertices=40):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices, radius=radius, depth=depth, location=location, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    bpy.ops.object.shade_smooth()
    if mat:
        obj.data.materials.append(mat)
    return obj


def rod(name, start, end, radius, mat):
    start, end = Vector(start), Vector(end)
    mid = (start + end) / 2
    obj = cylinder(name, tuple(mid), radius, (end - start).length, mat, vertices=12)
    obj.rotation_euler = (end - start).to_track_quat("Z", "Y").to_euler()
    return obj


def tapered_rod(name, start, end, r_bottom, r_top, mat):
    start, end = Vector(start), Vector(end)
    bpy.ops.mesh.primitive_cone_add(
        vertices=20, radius1=r_bottom, radius2=r_top, depth=(end - start).length,
        location=tuple((start + end) / 2))
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = (end - start).to_track_quat("Z", "Y").to_euler()
    bpy.ops.object.shade_smooth()
    if mat:
        obj.data.materials.append(mat)
    return obj


def cable(name, points, radius, mat):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = 3
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for point, co in zip(spline.bezier_points, points):
        point.co = co
        point.handle_left_type = point.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(name, curve)
    scene.collection.objects.link(obj)
    curve.materials.append(mat)
    return obj


def flat_text(name, body, location, size, mat, yaw=0.0):
    bpy.ops.object.text_add(location=location, rotation=(0, 0, yaw))
    obj = bpy.context.object
    obj.name = name
    obj.data.body = body
    obj.data.size = size
    obj.data.align_x = obj.data.align_y = "CENTER"
    obj.data.extrude = 0.0015
    obj.data.materials.append(mat)
    return obj


# Room: one real scanned plank floor, plaster wall, skirting with top bead
box("Wood floor", (0, -0.28, -0.035), (24, 8.74, 0.07), floor_mat)
box("Back wall", (0, 2.42, 3.0), (26, 0.16, 6.1), wall_mat)
box("Skirting", (0, 2.31, 0.07), (26, 0.05, 0.14), cream)
box("Skirting bead", (0, 2.295, 0.145), (26, 0.035, 0.025), cream, bevel=0.008)
# Wall outlet the laptop charger plugs into
box("Wall outlet", (0.72, 2.325, 0.32), (0.16, 0.03, 0.16), cream, bevel=0.01)
for i, dx in enumerate((-0.035, 0.035)):
    cylinder(f"Outlet socket {i}", (0.72 + dx, 2.305, 0.32), 0.021, 0.012,
             dark_metal, rotation=(math.radians(90), 0, 0))
# Rug with woven border
box("Rug", (0, -0.45, 0.016), (3.7, 2.5, 0.032), rug_mat, bevel=0.012)
for name, loc, dims in [
    ("Rug edge N", (0, 0.72, 0.034), (3.5, 0.09, 0.006)),
    ("Rug edge S", (0, -1.62, 0.034), (3.5, 0.09, 0.006)),
    ("Rug edge W", (-1.72, -0.45, 0.034), (0.09, 2.3, 0.006)),
    ("Rug edge E", (1.72, -0.45, 0.034), (0.09, 2.3, 0.006)),
]:
    box(name, loc, dims, rug_border)

# Rug fringe along the camera-facing edge, strands slightly uneven
for i in range(46):
    fx = -1.78 + i * 0.079
    rod(f"Rug fringe {i}", (fx, -1.70, 0.018),
        (fx + random.uniform(-0.012, 0.012), -1.70 - random.uniform(0.09, 0.14), 0.012),
        0.006, cream)

# Window: frame, cross mullions, sill, glowing daylight pane, linen curtain
box("Window pane", (-1.95, 2.325, 2.05), (1.5, 0.03, 1.62), window_mat)
for name, loc, dims in [
    ("Win frame T", (-1.95, 2.30, 2.90), (1.66, 0.09, 0.09)),
    ("Win frame B", (-1.95, 2.30, 1.20), (1.66, 0.09, 0.09)),
    ("Win frame L", (-2.74, 2.30, 2.05), (0.09, 0.09, 1.78)),
    ("Win frame R", (-1.16, 2.30, 2.05), (0.09, 0.09, 1.78)),
    ("Win mullion V", (-1.95, 2.31, 2.05), (0.05, 0.06, 1.62)),
    ("Win mullion H", (-1.95, 2.31, 2.05), (1.5, 0.06, 0.05)),
    ("Win sill", (-1.95, 2.24, 1.14), (1.8, 0.22, 0.05)),
]:
    box(name, loc, dims, cream, bevel=0.01)
# Inner reveal depth + a faintly reflective glass sheet in front of the pane
for name, loc, dims in [
    ("Win reveal T", (-1.95, 2.36, 2.86), (1.58, 0.10, 0.05)),
    ("Win reveal L", (-2.70, 2.36, 2.05), (0.05, 0.10, 1.66)),
    ("Win reveal R", (-1.20, 2.36, 2.05), (0.05, 0.10, 1.66)),
]:
    box(name, loc, dims, cream)
glass_pane_mat = material("Window glass", (0.92, 0.95, 0.96), 0.05)
_glass_bsdf = _principled(glass_pane_mat)
_glass_bsdf.inputs["Alpha"].default_value = 0.14
if "Specular IOR Level" in _glass_bsdf.inputs:
    _glass_bsdf.inputs["Specular IOR Level"].default_value = 1.0
bpy.ops.mesh.primitive_plane_add(location=(-1.95, 2.29, 2.05),
                                 rotation=(math.radians(90), 0, 0))
glass_pane = bpy.context.object
glass_pane.name = "Window glass pane"
glass_pane.dimensions = (1.5, 1.62, 0)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
glass_pane.data.materials.append(glass_pane_mat)
# Wavy curtain panel beside the window
bpy.ops.mesh.primitive_grid_add(x_subdivisions=48, y_subdivisions=24, size=1,
                                location=(-2.95, 2.22, 2.0), rotation=(math.radians(90), 0, 0))
curtain = bpy.context.object
curtain.name = "Linen curtain"
curtain.dimensions = (0.55, 0.02, 1.95)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
for v in curtain.data.vertices:
    v.co.y += 0.045 * math.sin(v.co.x * 55.0)
curtain.data.materials.append(cream)
rod("Curtain rod", (-3.3, 2.2, 3.02), (-0.95, 2.2, 3.02), 0.016, dark_metal)

# Framed print + wall shelf with books/vase on the right wall area
box("Print frame", (1.55, 2.32, 2.55), (0.95, 0.045, 0.72), desk_wood, bevel=0.008)
def landscape_print_material():
    """Small in-script landscape print: sky gradient, sun, layered hills, grain."""
    w, h = 512, 384
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.ones((h, w, 4), dtype=np.float32)
    sky_top = np.array([0.78, 0.82, 0.80])
    sky_low = np.array([0.94, 0.88, 0.76])
    t = (yy / h)[..., None]
    img[:, :, :3] = sky_low * (1 - t) + sky_top * t
    sun = (xx - 150) ** 2 + (yy - 270) ** 2 < 52 ** 2
    img[sun, :3] = (0.82, 0.45, 0.28)
    for base, amp, freq, phase, col in [
            (150, 26, 0.011, 0.0, (0.55, 0.62, 0.48)),
            (105, 20, 0.017, 2.1, (0.38, 0.48, 0.34)),
            (58, 14, 0.023, 4.0, (0.24, 0.34, 0.22))]:
        ridge = base + amp * np.sin(xx * freq + phase) + 8 * np.sin(xx * 0.05 + phase)
        img[yy < ridge, :3] = col
    rng = np.random.default_rng(11)
    img[:, :, :3] += rng.normal(0, 0.012, (h, w, 1)).astype(np.float32)
    image = bpy.data.images.new("Landscape print", w, h, alpha=False)
    image.pixels = np.clip(img, 0, 1).ravel().tolist()
    image.pack()
    mat = material("Print paper", (1, 1, 1), 0.92)
    tex = _node(mat, "ShaderNodeTexImage", -400, 0)
    tex.image = image
    mat.node_tree.links.new(tex.outputs["Color"],
                            _principled(mat).inputs["Base Color"])
    return mat


box("Print mat board", (1.55, 2.295, 2.55), (0.88, 0.015, 0.65), cream)
bpy.ops.mesh.primitive_plane_add(location=(1.55, 2.282, 2.55),
                                 rotation=(math.radians(90), 0, 0))
print_plane = bpy.context.object
print_plane.name = "Landscape print"
print_plane.dimensions = (0.78, 0.55, 0)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
print_plane.data.materials.append(landscape_print_material())
box("Shelf", (2.85, 2.18, 1.95), (1.15, 0.30, 0.045), desk_wood, bevel=0.01)
shelf_cols = [(0.30, 0.12, 0.06), (0.14, 0.22, 0.13), (0.55, 0.42, 0.24), (0.20, 0.20, 0.20)]
for i, col in enumerate(shelf_cols):
    box(f"Shelf book {i}", (2.48 + i * 0.085, 2.18, 2.13), (0.07, 0.20, 0.32),
        add_grain(material(f"Shelf cover {i}", col, 0.85),
                  tuple(v * 0.8 for v in col), tuple(min(1, v * 1.2) for v in col),
                  scale=8, bump=0.2), bevel=0.006)
cylinder("Shelf vase", (3.15, 2.18, 2.10), 0.075, 0.26, ceramic)

# Desk: oak top, steel legs, drawer unit with handles
box("Desk top", (0.1, 0.55, 1.02), (2.9, 1.15, 0.07), desk_wood, bevel=0.018)
for i, (x, y) in enumerate([(-1.25, 0.12), (-1.25, 0.98)]):
    box(f"Desk leg {i + 1}", (x, y, 0.49), (0.07, 0.07, 0.98), dark_metal)
box("Drawer unit", (1.18, 0.55, 0.50), (0.62, 1.0, 0.96), cream, bevel=0.015)
for i, z in enumerate((0.78, 0.48, 0.18)):
    box(f"Drawer front {i}", (1.18, 0.035, z), (0.54, 0.03, 0.26), desk_wood, bevel=0.008)
    rod(f"Drawer handle {i}", (1.02, 0.0, z + 0.06), (1.34, 0.0, z + 0.06), 0.011, dark_metal)

# Laptop: aluminium body, individual keys, trackpad, editor screen texture
def editor_screen_material():
    w, h = 640, 400
    img = np.ones((h, w, 4), dtype=np.float32)
    img[:, :, :3] = (0.93, 0.92, 0.89)                      # editor background

    def rect(y0, y1, x0, x1, col):
        img[max(0, y0):y1, max(0, x0):x1, :3] = col

    rect(h - 34, h, 0, w, (0.88, 0.87, 0.84))               # title bar
    for i, col in enumerate([(0.85, 0.35, 0.28), (0.92, 0.72, 0.30), (0.42, 0.68, 0.42)]):
        rect(h - 24, h - 12, 14 + i * 22, 26 + i * 22, col)  # window dots
    rect(0, h - 34, 0, 128, (0.90, 0.89, 0.86))             # sidebar
    rect(0, 22, 0, w, (0.30, 0.42, 0.30))                   # status bar (sage)
    rng = random.Random(7)
    for i in range(9):                                       # sidebar files
        y = h - 70 - i * 30
        rect(y, y + 9, 34, 34 + rng.randint(45, 80),
             (0.55, 0.54, 0.50) if i != 2 else (0.25, 0.38, 0.25))
    palette = [(0.25, 0.40, 0.28), (0.62, 0.32, 0.18), (0.30, 0.30, 0.30),
               (0.55, 0.45, 0.25), (0.38, 0.38, 0.36)]
    for row in range(17):                                    # code lines
        y = h - 78 - row * 19
        if y < 34:
            break
        rect(y + 1, y + 7, 140, 152, (0.62, 0.61, 0.57))     # line number
        if row == 6:
            rect(y - 3, y + 12, 160, w - 14, (0.90, 0.92, 0.86))  # active line
        x = 168 + rng.choice([0, 0, 24, 48, 72])
        for _ in range(rng.randint(2, 5)):
            length = rng.randint(28, 95)
            rect(y, y + 8, x, min(w - 18, x + length), rng.choice(palette))
            x += length + 14
            if x > w - 60:
                break
    image = bpy.data.images.new("Code editor", w, h, alpha=False)
    image.pixels = img.ravel().tolist()
    image.pack()
    mat = material("Laptop screen", (1, 1, 1), 0.35, emission=(1, 1, 1), strength=0.38)
    tex = _node(mat, "ShaderNodeTexImage", -400, 0)
    tex.image = image
    nt = mat.node_tree
    nt.links.new(tex.outputs["Color"], _principled(mat).inputs["Base Color"])
    for key in ("Emission Color", "Emission"):
        if key in _principled(mat).inputs:
            nt.links.new(tex.outputs["Color"], _principled(mat).inputs[key])
            break
    return mat


lap_x, lap_y, desk_z = -0.18, 0.40, 1.055
box("Laptop base", (lap_x, lap_y, desk_z + 0.018), (0.88, 0.60, 0.036), alu, bevel=0.014)
for r in range(5):
    for c in range(14):
        box(f"Key {r}-{c}", (lap_x - 0.345 + c * 0.053, lap_y + 0.185 - r * 0.052,
                             desk_z + 0.042), (0.046, 0.045, 0.012), key_mat, bevel=0.004)
box("Spacebar", (lap_x, lap_y - 0.085, desk_z + 0.042), (0.30, 0.045, 0.012),
    key_mat, bevel=0.004)
box("Trackpad", (lap_x, lap_y - 0.205, desk_z + 0.038), (0.30, 0.19, 0.006),
    material("Trackpad glass", (0.36, 0.37, 0.38), 0.22, metallic=0.6), bevel=0.008)
tilt = math.radians(-13)
box("Laptop lid", (lap_x, lap_y + 0.345, desk_z + 0.30), (0.88, 0.032, 0.58),
    alu, bevel=0.014, rotation=(tilt, 0, 0))
bpy.ops.mesh.primitive_plane_add(location=(lap_x, lap_y + 0.318, desk_z + 0.302),
                                 rotation=(math.radians(90) + tilt, 0, 0))
display = bpy.context.object
display.name = "Laptop display"
display.dimensions = (0.80, 0.50, 0)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
display.data.materials.append(editor_screen_material())

# Mug, notebook + pen, phone
cylinder("Mug", (0.58, 0.26, desk_z + 0.10), 0.082, 0.20, ceramic)
cylinder("Coffee surface", (0.58, 0.26, desk_z + 0.192), 0.072, 0.01, coffee_mat)
bpy.ops.mesh.primitive_torus_add(major_radius=0.058, minor_radius=0.014,
                                 location=(0.672, 0.26, desk_z + 0.10),
                                 rotation=(0, math.radians(90), 0))
mug_handle = bpy.context.object
mug_handle.name = "Mug handle"
mug_handle.data.materials.append(ceramic)
box("Notebook", (0.52, 0.78, desk_z + 0.016), (0.42, 0.30, 0.032), pages_mat,
    bevel=0.006, rotation=(0, 0, 0.18))
box("Notebook cover", (0.52, 0.78, desk_z + 0.036), (0.44, 0.32, 0.008),
    sage_fabric, bevel=0.006, rotation=(0, 0, 0.18))
rod("Pen", (0.38, 0.66, desk_z + 0.05), (0.62, 0.88, desk_z + 0.05), 0.011, dark_metal)
box("Phone", (-0.85, 0.18, desk_z + 0.012), (0.17, 0.35, 0.024), glass_mat,
    bevel=0.02, rotation=(0, 0, -0.35))

# Charger cable: laptop side, draped off the desk back, down to the outlet
cable("Charging cable", [
    (lap_x + 0.45, lap_y + 0.18, desk_z + 0.03),
    (0.55, 0.78, desk_z + 0.02),
    (0.78, 1.02, desk_z - 0.10),
    (0.74, 1.55, 0.62),
    (0.72, 2.18, 0.36),
    (0.72, 2.30, 0.32),
], 0.009, key_mat)
box("Charger brick", (0.72, 2.27, 0.32), (0.07, 0.09, 0.07), cream, bevel=0.015)
# Loose papers, spectacles, coffee crema, notebook label
for i, yaw in enumerate((0.06, -0.10)):
    box(f"Loose paper {i}", (-0.78 + i * 0.03, 0.72, desk_z + 0.004 + i * 0.004),
        (0.42, 0.58, 0.004), pages_mat, bevel=0.002, rotation=(0, 0, yaw))
for i, gx in enumerate((-0.88, -0.70)):
    bpy.ops.mesh.primitive_torus_add(major_radius=0.055, minor_radius=0.005,
                                     location=(gx, 0.70, desk_z + 0.018))
    lens = bpy.context.object
    lens.name = f"Spectacle lens {i}"
    lens.scale = (1.0, 0.82, 1.0)
    lens.data.materials.append(dark_metal)
rod("Spectacle bridge", (-0.825, 0.70, desk_z + 0.018),
    (-0.755, 0.70, desk_z + 0.018), 0.004, dark_metal)
cylinder("Coffee crema", (0.565, 0.245, desk_z + 0.198), 0.045, 0.004,
         material("Crema", (0.45, 0.28, 0.14), 0.35))
flat_text("Notebook label", "NOTES", (0.52, 0.78, desk_z + 0.042), 0.055,
          cream, yaw=0.18)

# Books with page blocks between covers
book_specs = [
    ("Book sage", (1.02, 0.74), (0.54, 0.40, 0.075), sage_fabric, 0.05),
    ("Book cream", (1.00, 0.74), (0.48, 0.36, 0.07), cream, -0.09),
    ("Book terracotta", (1.03, 0.73), (0.42, 0.32, 0.065), terra, 0.15),
]
z_cursor = desk_z
for name, (bx, by), (bw, bd, bh), cover, yaw in book_specs:
    box(name + " pages", (bx, by, z_cursor + bh / 2), (bw - 0.025, bd - 0.02, bh - 0.016),
        pages_mat, bevel=0.004, rotation=(0, 0, yaw))
    box(name + " cover top", (bx, by, z_cursor + bh - 0.006), (bw, bd, 0.012),
        cover, bevel=0.005, rotation=(0, 0, yaw))
    box(name + " cover base", (bx, by, z_cursor + 0.006), (bw, bd, 0.012),
        cover, bevel=0.005, rotation=(0, 0, yaw))
    z_cursor += bh

flat_text("Book title", "FIELD NOTES", (1.03, 0.73, z_cursor + 0.002), 0.052,
          cream, yaw=0.15)

# Desk lamp: steel base/stem, linen shade, warm bulb
cylinder("Lamp base", (-1.08, 0.80, desk_z + 0.022), 0.14, 0.045, dark_metal)
rod("Lamp stem", (-1.08, 0.80, desk_z + 0.04), (-1.08, 0.80, desk_z + 0.62), 0.018, dark_metal)
bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=0.24, radius2=0.135, depth=0.30,
                                location=(-1.08, 0.80, desk_z + 0.76))
shade = bpy.context.object
shade.name = "Lamp shade"
bpy.ops.object.shade_smooth()
shade.data.materials.append(shade_mat)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.045, location=(-1.08, 0.80, desk_z + 0.68))
bulb_mesh = bpy.context.object
bulb_mesh.name = "Bulb"
bulb_mesh.data.materials.append(
    material("Bulb glass", (1, 0.85, 0.6), 0.3, emission=(1, 0.72, 0.4), strength=6))

# Chair: fabric seat + back, oak legs
box("Chair seat", (0.02, -0.52, 0.64), (0.62, 0.58, 0.09), sage_fabric, bevel=0.035)
box("Chair back", (0.02, -0.84, 1.02), (0.58, 0.07, 0.62), sage_fabric,
    bevel=0.035, rotation=(math.radians(-8), 0, 0))
for i, (x, y) in enumerate([(-0.24, -0.74), (0.28, -0.74), (-0.24, -0.30), (0.28, -0.30)]):
    tapered_rod(f"Chair leg {i}", (x, y, 0.02), (x * 0.92, y + 0.02, 0.62),
                0.020, 0.034, desk_wood)
# Cushion piping around the seat edge + back buttons
piping_mat = material("Sage piping", (0.07, 0.13, 0.07), 0.95)
for name, a, b in [
        ("Seat piping F", (-0.27, -0.24, 0.685), (0.31, -0.24, 0.685)),
        ("Seat piping B", (-0.27, -0.80, 0.685), (0.31, -0.80, 0.685)),
        ("Seat piping L", (-0.27, -0.80, 0.685), (-0.27, -0.24, 0.685)),
        ("Seat piping R", (0.31, -0.80, 0.685), (0.31, -0.24, 0.685))]:
    rod(name, a, b, 0.011, piping_mat)
for i, bx in enumerate((-0.13, 0.02, 0.17)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.018, location=(bx, -0.795, 1.05))
    button = bpy.context.object
    button.name = f"Chair button {i}"
    button.scale = (1, 0.45, 1)
    button.data.materials.append(piping_mat)

# Plant: textured pot, soil, branching stems, many individual leaves
pot_x, pot_y = 2.15, 1.45
cylinder("Plant pot", (pot_x, pot_y, 0.27), 0.30, 0.54, terra, vertices=48)
cylinder("Pot rim", (pot_x, pot_y, 0.545), 0.325, 0.07, terra, vertices=48)
cylinder("Soil", (pot_x, pot_y, 0.565), 0.28, 0.03, soil_mat, vertices=48)


def leaf_mesh(width, length, curl, name):
    # Centre ridge raised (midrib fold), tip drooping: reads as a real leaf.
    verts = [(0, 0, 0), (-width, length * 0.38, curl * 0.3),
             (-width * 0.55, length * 0.78, curl * 0.7), (0, length, curl),
             (width * 0.55, length * 0.78, curl * 0.7),
             (width, length * 0.38, curl * 0.3), (0, length * 0.42, curl + 0.022)]
    faces = [(0, 1, 6), (1, 2, 6), (2, 3, 6), (3, 4, 6), (4, 5, 6), (5, 0, 6)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    return mesh


leaf_geos = [leaf_mesh(0.055, 0.24, 0.035, "Leaf shape A"),
             leaf_mesh(0.042, 0.30, 0.055, "Leaf shape B"),
             leaf_mesh(0.068, 0.20, 0.02, "Leaf shape C")]
for geo, mat in zip(leaf_geos, leaf_mats):
    geo.materials.append(mat)
leaf_count = 0
for branch in range(9):
    ang = branch / 9 * math.tau + random.uniform(-0.2, 0.2)
    lean = random.uniform(0.10, 0.34)
    top = Vector((pot_x + math.cos(ang) * lean, pot_y + math.sin(ang) * lean,
                  random.uniform(1.25, 1.72)))
    base = Vector((pot_x + random.uniform(-0.06, 0.06),
                   pot_y + random.uniform(-0.06, 0.06), 0.56))
    rod(f"Stem {branch}", tuple(base), tuple(top), 0.014, stem_mat)
    for step in range(9):
        t = 0.35 + 0.65 * step / 8
        pos = base.lerp(top, t)
        for side in (-1, 1):
            leaf = bpy.data.objects.new(f"Leaf {leaf_count}",
                                        random.choice(leaf_geos))
            scene.collection.objects.link(leaf)
            leaf.location = pos + Vector((random.uniform(-0.03, 0.03),
                                          random.uniform(-0.03, 0.03), 0.01))
            leaf.rotation_euler = (
                random.uniform(0.5, 1.15), random.uniform(-0.35, 0.35),
                ang + side * random.uniform(0.5, 1.1))
            s = random.uniform(0.8, 1.45)
            leaf.scale = (s, s * random.uniform(0.9, 1.3), s)
            solid = leaf.modifiers.new("Thickness", "SOLIDIFY")
            solid.thickness = 0.004
            leaf_count += 1

# Lights: window daylight key, warm lamp, soft camera-side fill
bpy.ops.object.light_add(type="AREA", location=(-2.0, 1.55, 2.15))
key = bpy.context.object
key.name = "Window daylight"
key.rotation_euler = (Vector((0.3, 0.2, 0.85)) - key.location).to_track_quat("-Z", "Y").to_euler()
key.data.energy = 700 if USE_HDRI else 900
key.data.shape = "RECTANGLE"
key.data.size = 1.5
key.data.size_y = 1.6
key.data.color = (1.0, 0.96, 0.89)

bpy.ops.object.light_add(type="POINT", location=(-1.08, 0.74, desk_z + 0.66))
bulb = bpy.context.object
bulb.name = "Lamp bulb light"
bulb.data.energy = 22
bulb.data.color = (1.0, 0.70, 0.40)
bulb.data.shadow_soft_size = 0.10

bpy.ops.object.light_add(type="AREA", location=(1.5, -3.6, 3.2))
fill = bpy.context.object
fill.name = "Soft fill"
fill.rotation_euler = (Vector((0, 0.6, 0.9)) - fill.location).to_track_quat("-Z", "Y").to_euler()
fill.data.energy = 55 if USE_HDRI else 140
fill.data.size = 4.0
fill.data.color = (0.98, 0.96, 0.92)

world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
hdri_path = os.path.join(ASSET_DIR, "small_empty_room_1_1k.hdr")
if USE_HDRI and os.path.isfile(hdri_path):
    # Real indoor HDRI ambient; low strength so the window key still models
    # the room and the interior does not blow out.
    wnt = world.node_tree
    coord = wnt.nodes.new("ShaderNodeTexCoord")
    mapping = wnt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value = (0, 0, math.radians(35))
    env = wnt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(hdri_path)
    wnt.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
    wnt.links.new(mapping.outputs["Vector"], env.inputs["Vector"])
    wnt.links.new(env.outputs["Color"], bg.inputs[0])
    bg.inputs[1].default_value = 0.22
    print("HDRI world: small_empty_room_1 strength 0.22")
else:
    bg.inputs[0].default_value = (0.90, 0.88, 0.83, 1)
    bg.inputs[1].default_value = 0.20
    print("HDRI world: off (flat ambient)")

# Camera + render settings
bpy.ops.object.camera_add(location=(3.9, -5.1, 2.95))
camera = bpy.context.object
camera.data.lens = 40
camera.data.dof.use_dof = True
camera.data.dof.aperture_fstop = 5.6
scene.camera = camera
TARGET = Vector((-0.05, 0.55, 0.95))


def place_camera(theta_deg, radius, height):
    theta = math.radians(theta_deg)
    camera.location = (TARGET.x + radius * math.sin(theta),
                       TARGET.y - radius * math.cos(theta), height)
    camera.rotation_euler = (TARGET - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.dof.focus_distance = (TARGET - camera.location).length


scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "Medium High Contrast"
except (TypeError, ValueError):
    # Look enum names differ across Blender versions; keep the default.
    pass
scene.render.image_settings.file_format = "PNG"

if ENGINE == "EEVEE":
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    eevee = scene.eevee
    eevee.taa_render_samples = 64
    for attr, val in (("shadow_ray_count", 2), ("shadow_step_count", 8),
                      ("use_gtao", True), ("gtao_distance", 0.6),
                      ("gtao_factor", 1.2), ("use_bloom", False),
                      ("use_raytracing", True)):
        if hasattr(eevee, attr):
            setattr(eevee, attr, val)
else:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    # Trim invisible cost: fewer bounces, clamped indirect, no caustics.
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 2
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.sample_clamp_indirect = 5.0
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.cycles.blur_glossy = 1.0

print(f"Scene objects: {len(bpy.data.objects)} leaves: {leaf_count} mode: {MODE} engine: {ENGINE}")

if MODE == "still":
    scene.cycles.samples = STILL_SAMPLES
    scene.cycles.adaptive_threshold = STILL_THRESHOLD
    scene.render.resolution_x = STILL_W
    scene.render.resolution_y = STILL_H
    place_camera(34, 6.5, 3.0)
    os.makedirs(os.path.dirname(RENDER_PATH) or ".", exist_ok=True)
    scene.render.filepath = RENDER_PATH
    bpy.ops.render.render(write_still=True)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print("LIVE_TEST_RENDER_DONE")
elif MODE == "bench":
    scene.render.resolution_x = GIF_W
    scene.render.resolution_y = GIF_H
    if ENGINE == "CYCLES":
        scene.cycles.samples = GIF_SAMPLES
        scene.cycles.adaptive_threshold = GIF_THRESHOLD
    os.makedirs(OUT_DIR, exist_ok=True)
    place_camera(34, 6.5, 3.0)
    scene.render.filepath = os.path.join(OUT_DIR, "bench.png")
    bpy.ops.render.render(write_still=True)
    print("LIVE_TEST_BENCH_DONE")
elif MODE == "test":
    scene.render.resolution_x = GIF_W
    scene.render.resolution_y = GIF_H
    if ENGINE == "CYCLES":
        scene.cycles.samples = GIF_SAMPLES
        scene.cycles.adaptive_threshold = GIF_THRESHOLD
    os.makedirs(OUT_DIR, exist_ok=True)
    for i, theta in enumerate((48, 0, -48)):
        place_camera(theta, 6.35, 2.9)
        scene.render.filepath = os.path.join(OUT_DIR, f"test_{i}.png")
        bpy.ops.render.render(write_still=True)
        print(f"TEST_FRAME {i} theta {theta}")
    print("LIVE_TEST_TEST_DONE")
else:  # orbit: swing +48 -> -48 -> +48, seamless loop, walls block a full 360
    scene.render.resolution_x = GIF_W
    scene.render.resolution_y = GIF_H
    if ENGINE == "CYCLES":
        scene.cycles.samples = GIF_SAMPLES
        scene.cycles.adaptive_threshold = GIF_THRESHOLD
    os.makedirs(OUT_DIR, exist_ok=True)
    for i in range(FRAMES):
        phase = i / FRAMES
        theta = 48.0 * math.cos(math.tau * phase)
        height = 2.9 + 0.22 * math.sin(math.tau * phase)
        place_camera(theta, 6.35, height)
        scene.render.filepath = os.path.join(OUT_DIR, f"frame_{i:03d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"ORBIT_FRAME {i + 1}/{FRAMES} theta {theta:.1f}", flush=True)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print("LIVE_TEST_ORBIT_DONE")
