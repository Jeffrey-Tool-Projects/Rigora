"""Blender entry point: model Imeru on the CC0 base and render her part by part.

    blender -b --factory-startup --python figure.py -- OUT [--preview] [--maps] [LAYER ...]

Every part is rendered alone, so what other parts hide is drawn too. ``--maps`` exports
the depths and shape-key offsets behind the pictures (alone, or along with the named
layers); without arguments both are written. ``--preview`` renders one picture of the
whole figure instead.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402
from mathutils.interpolate import poly_3d_calc  # noqa: E402

import costume  # noqa: E402
import facial  # noqa: E402
import lightmap  # noqa: E402
import tresses  # noqa: E402
from base import Base  # noqa: E402
from common import W, to_px  # noqa: E402
from geo import link  # noqa: E402
from toon import setup_scene  # noqa: E402


HAIR = ("bangs", "forelock", "ahoge", "side_r", "side_l", "hair_back", "hair_long_r",
        "hair_long_l")
#: Which parts take shade from which: only from those that move with them in the rig.
OCCLUSION = (
    (HAIR, (*HAIR, "face")),
    (("body", "body_back"), ("body", "jacket")), (("jacket",), ("jacket",)),
    (("arm_r",), ("arm_r",)), (("arm_l",), ("arm_l",)), (("ribbon",), ("ribbon",)),
)


#: Parts that throw shadows on another part while staying out of its picture.
CASTERS = {"body": ("jacket", "face"), "side_r": ("bangs",), "side_l": ("bangs", "forelock"),
           "hair_long_r": ("side_r",), "hair_long_l": ("side_l",)}
#: The base mesh behind each part of the face, for the shape keys that move it.
FACE_PARTS = {"face": "face", "mouth_inside": "mouth", "eye_white": "eye_white",
              "lash_r": "eyeline", "lash_l": "eyeline", "brow_r": "brow", "brow_l": "brow"}
#: The shape keys the 2D rig uses.
KEYS = ("blink_r", "blink_l", "joy_r", "joy_l", "wide", "mouth_a", "mouth_u", "mouth_up",
        "mouth_down", "brow_down", "brow_sad", "brow_up")
#: Lattice spacing of the exported depths and shape-key offsets, in canvas pixels.
DEPTH_STEP, KEY_STEP = 4, 2


def build(open_mouth: bool = True) -> tuple[Base, dict[str, bpy.types.Collection]]:
    """Every part of the model, one collection per layer of the puppet."""
    collections: dict[str, bpy.types.Collection] = {}

    def add(layer: str, obj: bpy.types.Object) -> None:
        if layer not in collections:
            collections[layer] = bpy.data.collections.new(layer)
            bpy.context.scene.collection.children.link(collections[layer])
        link(obj, collections[layer])

    base = Base()
    facial.build(base, add, open_mouth)
    costume.build(base, add)
    tresses.build(base, add)
    lightmap.bake(collections, OCCLUSION)
    return base, collections


def show(collections: dict, layer: str) -> None:
    """Leave only *layer* visible, with its casters throwing shadows unseen."""
    casters = CASTERS.get(layer, ())
    # Changing visibility rebuilds the cache behind all_objects, so list the objects first.
    objects = [(name, obj) for name, collection in collections.items()
               for obj in collection.all_objects]
    for name, obj in objects:
        obj.hide_render = name != layer and name not in casters
        obj.visible_camera = name == layer


def picture(path: Path) -> None:
    """Render the scene to *path*."""
    settings = bpy.context.scene.render
    settings.image_settings.file_format = "PNG"
    settings.image_settings.color_mode = "RGBA"
    settings.image_settings.compression = 15
    settings.filepath = str(path)
    started = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    print(f"rendered {path.stem} in {time.perf_counter() - started:.1f}s", flush=True)


def _canvas_mesh(objects) -> tuple[np.ndarray, list[list[int]]]:
    """The vertices (canvas space) and polygons of *objects*, without their ink lines."""
    points: list[tuple[float, float, float]] = []
    polygons: list[list[int]] = []
    for obj in objects:
        hull = obj.modifiers.get("outline")
        if hull:
            hull.show_viewport = False
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        start = len(points)
        points += [to_px(obj.matrix_world @ v.co) for v in mesh.vertices]
        polygons += [[start + i for i in p.vertices] for p in mesh.polygons]
        evaluated.to_mesh_clear()
    return np.array(points), polygons


class Lattice:
    """Reads values of a surface at evenly spaced canvas points, seen from the front.

    Beside the surface the nearest point of its outline answers, so a drawing's soft edge
    and ink line move with the part they belong to.
    """

    def __init__(self, points: np.ndarray, polygons, step: int, margin: int = 12):
        low = np.floor((points[:, :2].min(axis=0) - margin) / step) * step
        high = points[:, :2].max(axis=0) + margin
        self.box = np.array([low[0], low[1], step], np.float32)
        self.points, self.polygons = points, polygons
        self.shape = tuple(int(v) for v in np.ceil((high - low) / step)[::-1] + 1)
        solid = BVHTree.FromPolygons([Vector(p) for p in points], polygons)
        flat = BVHTree.FromPolygons([Vector((p[0], p[1], 0.0)) for p in points], polygons)
        self.hits = []
        for j in range(self.shape[0]):
            for i in range(self.shape[1]):
                x, y = low[0] + i * step, low[1] + j * step
                hit = solid.ray_cast(Vector((x, y, 2000.0)), Vector((0, 0, -1.0)))
                if hit[0] is None:
                    near = flat.find_nearest(Vector((x, y, 0.0)))
                    self.hits.append((near[2], near[0].x, near[0].y))
                else:
                    self.hits.append((hit[2], x, y))

    def read(self, values: np.ndarray) -> np.ndarray:
        """*values* (one row per vertex) interpolated at every lattice point."""
        out = np.zeros((len(self.hits), values.shape[1]))
        for k, (face, x, y) in enumerate(self.hits):
            corners = self.polygons[face]
            weights = np.array(poly_3d_calc(
                [Vector((*self.points[i][:2], 0.0)) for i in corners], Vector((x, y, 0.0))))
            total = weights.sum()
            weights = weights / total if abs(total) > 1e-6 else np.full(len(corners),
                                                                       1 / len(corners))
            out[k] = weights @ values[corners]
        return out.reshape(*self.shape, -1)


def _face_piece(base: Base, layer: str, part: str) -> tuple[np.ndarray, list, np.ndarray]:
    """The points and faces of a face layer, and which vertices of *part* they are."""
    points, faces = base.verts(part), base.raw[f"{part}/faces"]
    if layer[-2:] not in ("_r", "_l"):
        return points, faces.tolist(), np.arange(len(points))
    own = (points[:, 0] - W / 2) * (1 if layer.endswith("_l") else -1) > 0
    used, inverse = np.unique(faces[own[faces].all(axis=1)], return_inverse=True)
    return points[used], inverse.reshape(-1, 3).tolist(), used


def export_maps(base: Base, collections: dict, path: Path) -> None:
    """Write what the 2D rig needs to move the parts the way the model would."""
    out: dict[str, np.ndarray] = {}
    for layer, collection in collections.items():
        points, polygons = _canvas_mesh([o for o in collection.all_objects if o.type == "MESH"])
        lattice = Lattice(points, polygons, DEPTH_STEP)
        out[f"{layer}/box"] = lattice.box
        out[f"{layer}/depth"] = lattice.read(points[:, 2:3])[..., 0].astype(np.float16)
    for layer, part in FACE_PARTS.items():
        points, faces, used = _face_piece(base, layer, part)
        lattice = Lattice(points, faces, KEY_STEP)
        out[f"{layer}/key_box"] = lattice.box
        for name in KEYS:
            delta = base.key(part, name)
            if delta is not None and np.abs(delta[used, :2]).max() > 0.05:
                out[f"{layer}/key/{name}"] = lattice.read(delta[used, :2]).astype(np.float16)
    for name in ("shoulder", "elbow", "wrist"):
        for side in ("r", "l"):
            out[f"joint/{name}_{side}"] = np.array(base.joint(f"{name}_{side}"), np.float32)
    out["joint/neck"] = np.array(base.joint("neck"), np.float32)
    np.savez_compressed(path, **out)
    print(f"maps: {len(out)} arrays, {path.stat().st_size / 1e6:.2f} MB", flush=True)


def main(argv: list[str]) -> None:
    """Render into the folder ``argv[0]``: the named layers (all by default) and the maps."""
    out = Path(argv[0]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    preview, maps = "--preview" in argv, "--maps" in argv
    wanted = {name for name in argv[1:] if not name.startswith("--")}
    setup_scene(16 if preview else 48)
    started = time.perf_counter()
    base, collections = build(open_mouth=not preview)
    unknown = wanted - set(collections)
    if unknown:
        raise SystemExit(f"no such layers: {sorted(unknown)}")
    print(f"built in {time.perf_counter() - started:.1f}s", flush=True)
    if preview:
        for layer, collection in collections.items():
            collection.hide_render = layer.startswith("hand_open")
        picture(out / "preview.png")
        return
    if maps or not wanted:
        export_maps(base, collections, out / "maps.npz")
    for layer in sorted(wanted or (() if maps else collections)):
        show(collections, layer)
        picture(out / f"{layer}.png")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:])
