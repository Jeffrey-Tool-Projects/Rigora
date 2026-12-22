"""Imeru's face: the CC0 head and features in her colours, one layer per moving part.

The skin has holes at the eyes and mouth. The whites, irises and the inside of the mouth
lie behind it, so the 2D rig closes an eye the way the 3D face does: the lid's skin comes
down over the eye, and nothing needs a clipping mask.
"""
from __future__ import annotations

import bpy
import numpy as np

from base import MODEL, SCALE, Base, part_object
from common import hexrgb
from normals import face_light
from ornament import GOLD_LINE, gold
from geo import ellipsoid, torus, tube
from toon import LIGHT_DIRECTION, _Graph, add_outline, flat, toon

SKIN, SKIN_SHADE, SKIN_LINE = "#FFEBDD", "#EDB7A2", "#8A4A42"
LASH, BROW = "#1B1A28", "#1E3A4A"
WHITE, WHITE_SHADE = "#FFFDF8", "#C9CBD8"
MOUTH, TONGUE = "#8E3440", "#E8808A"
IRIS = {"rim": "#4A2418", "top": "#7A3A18", "mid": "#D8892A", "low": "#FFD873",
        "pupil": "#2C1620", "glow": "#FFF0B0"}


def _image(name: str, colour_space: str = "sRGB") -> bpy.types.Image:
    image = bpy.data.images.load(str(MODEL / f"{name}.png"), check_existing=True)
    image.colorspace_settings.name = colour_space
    return image


def skin_material() -> bpy.types.Material:
    """The painted face (lids, nose, lips) in the skin's two tones."""
    material = bpy.data.materials.new("face_skin")
    g = _Graph(material)
    texture = g.node("ShaderNodeTexImage")
    texture.image = _image("face")
    # The painting's base tone divided out leaves its details, to lay over Imeru's skin.
    detail = g.mix(1.0, texture.outputs["Color"], "#F6D9C6", "DIVIDE")
    detail = g.mix(0.7, "#FFFFFF", detail)
    lit = g.math("GREATER_THAN", g.light(), 0.16)
    g.emit(g.mix(1.0, g.mix(lit, SKIN_SHADE, SKIN), detail, "MULTIPLY"))
    material.use_backface_culling = False
    return material


def decal(name: str, colour: str) -> bpy.types.Material:
    """A flat *colour* cut out by the alpha of the texture ``model/<name>.png``."""
    material = bpy.data.materials.new(name)
    g = _Graph(material)
    texture = g.node("ShaderNodeTexImage")
    texture.image = _image(name)
    emission = g.node("ShaderNodeEmission", Color=hexrgb(colour))
    clear = g.node("ShaderNodeBsdfTransparent")
    mix = g.node("ShaderNodeMixShader")
    g.link(texture.outputs["Alpha"], mix.inputs[0])
    g.link(clear.outputs[0], mix.inputs[1])
    g.link(emission.outputs[0], mix.inputs[2])
    out = g.node("ShaderNodeOutputMaterial")
    g.link(mix.outputs[0], out.inputs["Surface"])
    material.surface_render_method = "BLENDED"
    return material


def _ellipse(u, v, cx, cy, rx, ry, soft=0.02):
    r = np.sqrt(((u - cx) / rx) ** 2 + ((v - cy) / ry) ** 2)
    return np.clip((1.0 - r) / soft + 0.5, 0.0, 1.0)


def _over(canvas, colour: str, mask, strength: float = 1.0):
    rgb = np.array([int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    a = (mask * strength)[..., None]
    canvas[..., :3] = canvas[..., :3] * (1 - a) + rgb * a
    canvas[..., 3] = np.maximum(canvas[..., 3], mask)


#: The irises' ellipses in the texture the eye meshes are mapped to: centre and radii.
IRIS_UV = ((0.2495, 0.5), (0.7495, 0.5))
IRIS_RADII = (0.1165, 0.262)


def iris_images() -> tuple[bpy.types.Image, bpy.types.Image]:
    """The painted amber iris and its highlights, as textures for the eye meshes."""
    width, height = 1024, 512
    u, v = np.meshgrid((np.arange(width) + 0.5) / width, (np.arange(height) + 0.5) / height)
    iris, shine = np.zeros((height, width, 4)), np.zeros((height, width, 4))
    rx, ry = IRIS_RADII
    for cx, cy in IRIS_UV:
        def at(dx, dy, sx, sy, soft=0.05, cx=cx, cy=cy):
            return _ellipse(u, v, cx + dx * rx, cy + dy * ry, sx * rx, sy * ry, soft)
        disc = at(0, 0, 1, 1)
        _over(iris, IRIS["rim"], disc)
        inner = at(0, -0.02, 0.86, 0.88)
        _over(iris, IRIS["mid"], inner)
        _over(iris, IRIS["low"], np.minimum(inner, at(0, -0.72, 0.8, 0.62, 0.35)), 0.95)
        _over(iris, IRIS["top"], np.minimum(inner, at(0, 0.78, 1.1, 0.86, 0.22)), 0.95)
        _over(iris, IRIS["pupil"], at(0, 0.04, 0.36, 0.44, 0.08))
        _over(iris, IRIS["glow"], np.minimum(inner, at(0, -0.62, 0.42, 0.2, 0.3)), 0.8)
        # Both eyes catch the same light: the big glint is at the viewer's upper left.
        _over(shine, "#FFFFFF", at(-0.34, 0.42, 0.3, 0.27, 0.12))
        _over(shine, "#FFFFFF", at(0.4, -0.4, 0.13, 0.12, 0.2), 0.9)
    out = []
    for name, pixels in (("iris_paint", iris), ("shine_paint", shine)):
        image = bpy.data.images.new(name, width, height, alpha=True)
        image.pixels.foreach_set(pixels.astype(np.float32).ravel())
        image.pack()
        out.append(image)
    return out[0], out[1]


def painted(name: str, image: bpy.types.Image) -> bpy.types.Material:
    """An unlit material showing *image* with its alpha."""
    material = bpy.data.materials.new(name)
    g = _Graph(material)
    texture = g.node("ShaderNodeTexImage")
    texture.image = image
    emission = g.node("ShaderNodeEmission")
    g.link(texture.outputs["Color"], emission.inputs["Color"])
    clear, mix = g.node("ShaderNodeBsdfTransparent"), g.node("ShaderNodeMixShader")
    g.link(texture.outputs["Alpha"], mix.inputs[0])
    g.link(clear.outputs[0], mix.inputs[1])
    g.link(emission.outputs[0], mix.inputs[2])
    g.link(mix.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Surface"])
    material.surface_render_method = "BLENDED"
    return material


def _white_material() -> bpy.types.Material:
    """The white of the eye, shaded by the upper lid."""
    material = bpy.data.materials.new("eye_white")
    g = _Graph(material)
    y_px, _ = g.world_y()
    g.emit(g.mix(g.ease(y_px, 183.0, 189.0), WHITE_SHADE, WHITE))
    return material


def build(base: Base, add, open_mouth: bool = True) -> None:
    """Every layer of the face.

    The face is painted with its mouth open: the rig closes the lips again, so the picture
    has a real opening for the inside of the mouth to show through.
    """
    _smile(base)
    if open_mouth:
        for part in ("face", "mouth"):
            base.raw[f"{part}/verts"] = (base.raw[f"{part}/verts"]
                                         + base.raw[f"{part}/key/mouth_a"])
    face = part_object(base, "face", "face", skin_material(), subdivide=2)
    face_light(face, -LIGHT_DIRECTION)
    add_outline(face, SKIN_LINE, 1.5)
    add("face", face)
    add("eye_white", part_object(base, "eye_white", "eye_white", _white_material()))
    mouth = toon("mouth_inside", MOUTH, MOUTH)
    add("mouth_inside", part_object(base, "mouth", "mouth", mouth))
    iris, shine = iris_images()
    lash, line, brow = decal("eyelash", LASH), decal("eyeline", LASH), decal("brow", BROW)
    for side, sign in (("r", -1.0), ("l", 1.0)):
        def half(part, sign=sign):
            return (base.verts(part)[:, 0] - 512.0) * sign > 0
        for layer, part, material, lift in (
                (f"iris_{side}", "iris", painted("iris", iris), 0.0),
                (f"highlight_{side}", "highlight", painted("highlight", shine), 0.6),
                (f"lash_{side}", "eyeline", line, 0.0), (f"lash_{side}", "eyelash", lash, 0.6),
                (f"brow_{side}", "brow", brow, 0.0)):
            add(layer, part_object(base, f"{part}_{side}", part, material, mask=half(part),
                                   offset=lift))
        _earring(add, side, sign)


def _smile(base: Base) -> None:
    """Rest on a slight smile: raised mouth corners and relaxed brows are her neutral."""
    for part in ("face", "mouth"):
        base.raw[f"{part}/verts"] = (base.raw[f"{part}/verts"]
                                     + 0.8 * base.raw[f"{part}/key/mouth_up"])
    points = base.verts("face")
    x, y = points[:, 0] - 512.0, points[:, 1]
    corner = np.clip(np.abs(x) / 13.0, 0.0, 1.3) ** 2 * np.exp(-(((y - 243.0) / 9.0) ** 2))
    corner *= np.clip((26.0 - np.abs(x)) / 12.0, 0.0, 1.0)
    base.raw["face/verts"][:, 2] += (corner * 2.4 / SCALE).astype(np.float32)
    base.raw["brow/verts"] = base.raw["brow/verts"] + 0.6 * base.raw["brow/key/brow_joy"]


def _earring(add, side: str, sign: float) -> None:
    x, y, depth = 512.0 + sign * 77.0, 226.0, 6.0
    ring = torus(f"earring_{side}", (x, y, depth), 5.0, 1.4, gold())
    add_outline(ring, GOLD_LINE, 1.0)
    add("earrings", ring)
    drop = tube(f"earring_drop_{side}", [(x, y + 6 + t * 26, depth) for t in
                                         (0.0, 0.2, 0.5, 0.8, 1.0)],
                [(0.8, 0.8), (3.4, 3.0), (4.2, 3.4), (2.0, 1.8), (0.0, 0.0)], gold(), segments=8)
    add_outline(drop, GOLD_LINE, 1.0)
    add("earrings", drop)
    bead = ellipsoid(f"earring_bead_{side}", (x, y + 6, depth + 3), (2.6, 2.6, 2.6),
                     flat("pearl", "#FFF6E2"), segments=12)
    add("earrings", bead)
