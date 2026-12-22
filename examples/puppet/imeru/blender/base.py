"""The CC0 base character as Blender objects in Imeru's canvas space.

``cc0_base.npz`` (written by ``prepare_base.py``) holds metres with the character facing
the viewer. :class:`Base` scales it onto the puppet canvas, hands out selected parts as
objects, and answers "how deep is the surface at this pixel", which is what clothes drawn
as flat outlines (``geo.sheet``) are draped over.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from common import CX, H, PX, W, px

MODEL = Path(__file__).resolve().parents[1] / "model"
#: Canvas pixels per metre, and the canvas y of the ground.
SCALE, GROUND = 890.0, 1510.0
#: The head is drawn a little smaller than the base's, about its joint with the neck.
HEAD_SCALE = 0.95
HEAD_PARTS = ("face", "mouth", "eye_white", "iris", "highlight", "eyeline", "eyelash", "brow",
              "hair")

Pick = Callable[[np.ndarray, "Base", str], np.ndarray]


class Base:
    """The arrays of the base character, converted to canvas pixels ``(x, y, depth)``."""

    def __init__(self, path: Path = MODEL / "cc0_base.npz"):
        with np.load(path, allow_pickle=False) as data:
            self.raw = {name: data[name] for name in data.files}
        self.neck = self.raw["joint/neck"].astype(float)
        self._trees: dict[str, BVHTree] = {}

    def canvas(self, points: np.ndarray, head: bool = False) -> np.ndarray:
        """Metres facing the viewer to canvas ``(x, y, depth)``."""
        p = np.asarray(points, float)
        if head:
            p = self.neck + (p - self.neck) * HEAD_SCALE
        return np.stack([CX + p[:, 0] * SCALE, GROUND - p[:, 2] * SCALE, -p[:, 1] * SCALE], 1)

    def verts(self, part: str, variant: str = "verts") -> np.ndarray:
        """The canvas positions of *part* (``variant`` picks the open hands of the skin)."""
        points = self.canvas(self.raw[f"{part}/{variant}"], part in HEAD_PARTS)
        if part == "skin":      # the neck eases from the body's scale to the head's
            head = self.canvas(self.raw[f"{part}/{variant}"], True)
            share = self.region("skin", "head")[:, None]
            points = points * (1 - share) + head * share
        return points

    def region(self, part: str, *names: str) -> np.ndarray:
        """How much every vertex of *part* belongs to the named body regions (0-1)."""
        total = np.zeros(len(self.raw[f"{part}/verts"]))
        for name in names:
            weight = self.raw.get(f"{part}/region/{name}")
            if weight is not None:
                total = total + weight
        return total

    def joint(self, name: str) -> tuple[float, float, float]:
        """A joint's canvas position."""
        return tuple(self.canvas(self.raw[f"joint/{name}"][None])[0])

    def key(self, part: str, name: str) -> np.ndarray | None:
        """A facial shape key as canvas-space vertex offsets ``(dx, dy, ddepth)``."""
        delta = self.raw.get(f"{part}/key/{name}")
        if delta is None:
            return None
        scale = SCALE * HEAD_SCALE
        return np.stack([delta[:, 0], -delta[:, 2], -delta[:, 1]], 1).astype(float) * scale

    def surface(self, part: str, mask: np.ndarray | None = None, tag: str = "") -> BVHTree:
        """A ray-cast tree over *part* in canvas space (cached under *tag*)."""
        name = f"{part}:{tag}"
        if name not in self._trees:
            faces = self.raw[f"{part}/faces"]
            if mask is not None:
                faces = faces[mask[faces].all(axis=1)]
            self._trees[name] = BVHTree.FromPolygons(
                [Vector(v) for v in self.verts(part)], faces.tolist())
        return self._trees[name]


#: Spacing of the depth samples a cloth is draped over, in pixels.
GRID = 5


def _depth_grid(tree: BVHTree, fallback: float) -> np.ndarray:
    """The surface's depth on a :data:`GRID` pixel lattice, carried on past its outline."""
    columns, rows = W // GRID + 1, H // GRID + 1
    toward = Vector((0.0, 0.0, -1.0))
    depth = np.full((rows, columns), np.nan)
    for j in range(rows):
        for i in range(columns):
            hit = tree.ray_cast(Vector((i * GRID, j * GRID, 1000.0)), toward)[0]
            if hit is not None:
                depth[j, i] = hit.z
    for _ in range(14):
        padded = np.pad(depth, 1, constant_values=np.nan)
        around = np.stack([padded[1:-1, :-2], padded[1:-1, 2:], padded[:-2, 1:-1],
                           padded[2:, 1:-1]])
        known = (~np.isnan(around)).sum(axis=0)
        mean = np.nansum(around, axis=0) / np.maximum(known, 1)
        depth = np.where(np.isnan(depth) & (known > 0), mean - 1.5, depth)
    return np.where(np.isnan(depth), fallback, depth)


def drape(tree: BVHTree, lift: float = 4.0, *, soft: int = 0, fallback: float = -20.0,
          ) -> Callable[[float, float], float]:
    """``depth(x, y)`` of the surface in *tree*, *lift* pixels proud of it.

    *soft* rounds of smoothing let cloth span hollows instead of clinging to them. Past
    the outline the surface curves gently away.
    """
    key = (id(tree), soft)
    if key not in _GRIDS:
        grid = _depth_grid(tree, fallback)
        for _ in range(soft):
            padded = np.pad(grid, 1, mode="edge")
            grid = np.maximum(grid, (padded[1:-1, :-2] + padded[1:-1, 2:] + padded[:-2, 1:-1]
                                     + padded[2:, 1:-1] + 2 * grid) / 6)
        _GRIDS[key] = (tree, grid)      # the tree is kept so its id stays its own
    grid = _GRIDS[key][1]

    def depth(x: float, y: float) -> float:
        u = min(max(x / GRID, 0.0), grid.shape[1] - 1.001)
        v = min(max(y / GRID, 0.0), grid.shape[0] - 1.001)
        i, j = int(u), int(v)
        s, t = u - i, v - j
        top = grid[j, i] * (1 - s) + grid[j, i + 1] * s
        bottom = grid[j + 1, i] * (1 - s) + grid[j + 1, i + 1] * s
        return float(top * (1 - t) + bottom * t) + lift
    return depth


_GRIDS: dict[tuple[int, int], tuple[BVHTree, np.ndarray]] = {}


def smooth(points: np.ndarray, faces: np.ndarray, rounds: int, pinned=None) -> np.ndarray:
    """Average every vertex with its neighbours *rounds* times (cloth over a body)."""
    edges = np.unique(np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]],
                                              faces[:, [2, 0]]]), axis=1), axis=0)
    a, b = edges.T
    out = points.astype(float).copy()
    degree = np.bincount(edges.ravel(), minlength=len(out))[:, None] + 1.0
    for _ in range(rounds):
        total = out.copy()
        np.add.at(total, a, out[b])
        np.add.at(total, b, out[a])
        moved = total / degree
        if pinned is not None:
            moved[pinned] = out[pinned]
        out = moved
    return out


def vertex_normals(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Area-weighted unit normals (canvas space, pointing out of the body)."""
    tri = points[faces]
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    out = np.zeros_like(points, dtype=float)
    for k in range(3):
        np.add.at(out, faces[:, k], normal)
    length = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.maximum(length, 1e-9)


def build_object(name: str, points: np.ndarray, faces: np.ndarray, material, *,
                 uv: np.ndarray | None = None, subdivide: int = 1,
                 rows: tuple[float, float] | None = None) -> bpy.types.Object:
    """A smooth-shaded object from canvas-space arrays; unused vertices are dropped.

    The subdivision is applied, so the object can take borrowed normals; *rows* then cuts
    it off straight above and below two canvas heights.
    """
    used, inverse = np.unique(faces, return_inverse=True)
    faces = inverse.reshape(-1, 3)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([px(*p) for p in points[used].tolist()], [], faces.tolist())
    if uv is not None:
        layer = mesh.uv_layers.new(name="uv")
        layer.data.foreach_set("uv", np.asarray(uv, np.float32).ravel())
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.materials.append(material)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if subdivide:
        modifier = obj.modifiers.new("smooth", "SUBSURF")
        modifier.levels = modifier.render_levels = subdivide
        modifier.boundary_smooth = "PRESERVE_CORNERS"
    apply_modifiers(obj)
    if rows:
        _cut_rows(obj, *rows)
    return obj


def apply_modifiers(obj: bpy.types.Object) -> None:
    """Replace *obj*'s mesh with the one its modifiers make."""
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = bpy.data.meshes.new_from_object(evaluated)
    obj.modifiers.clear()
    obj.data = mesh


def _cut_rows(obj: bpy.types.Object, top: float, bottom: float) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for y, up in ((top, 1.0), (bottom, -1.0)):
        geometry = [*bm.verts, *bm.edges, *bm.faces]
        bmesh.ops.bisect_plane(bm, geom=geometry, plane_co=px(CX, y), clear_outer=True,
                               plane_no=(0.0, 0.0, up))
    bm.to_mesh(obj.data)
    bm.free()


def part_object(base: Base, name: str, part: str, material, *, mask=None, offset: float = 0.0,
                relax: int = 0, variant: str = "verts", subdivide: int = 1,
                rows: tuple[float, float] | None = None,
                shape: Callable[[np.ndarray, np.ndarray], np.ndarray] | None = None):
    """*part* (or its vertices in *mask*), pushed *offset* px outwards, as an object.

    *relax* rounds of smoothing turn skin into cloth over it; *shape(points, normals)*
    may move the vertices further, and *rows* cuts the piece off between two heights.
    """
    points, faces = base.verts(part, variant), base.raw[f"{part}/faces"]
    keep = np.ones(len(faces), bool) if mask is None else mask[faces].all(axis=1)
    if relax:
        points = smooth(points, faces, relax)
    normals = vertex_normals(points, faces)
    if normals_point_in(points, faces, normals):
        normals = -normals
    points = points + normals * offset
    if shape:
        points = shape(points, normals)
    uv = base.raw[f"{part}/uv"].reshape(-1, 3, 2)[keep]
    return build_object(name, points, faces[keep], material, uv=uv, subdivide=subdivide,
                        rows=rows)


def normals_point_in(points: np.ndarray, faces: np.ndarray, normals: np.ndarray) -> bool:
    """Whether the winding of *faces* makes *normals* point into the body."""
    tri = points[faces]
    volume = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum()
    return bool(volume < 0)


def ring_profile(base: Base, part: str, mask: np.ndarray,
                 y: float) -> tuple[float, float, float, float]:
    """The cross-section of *part* at canvas *y*: centre x, half width, centre depth, half depth."""
    points, faces = base.verts(part), base.raw[f"{part}/faces"]
    faces = faces[mask[faces].any(axis=1)]
    a = points[faces].reshape(-1, 3)
    b = points[np.roll(faces, -1, axis=1)].reshape(-1, 3)
    crossing = (a[:, 1] - y) * (b[:, 1] - y) < 0
    a, b = a[crossing], b[crossing]
    t = ((y - a[:, 1]) / (b[:, 1] - a[:, 1]))[:, None]
    cut = a + (b - a) * t
    lo, hi = cut.min(axis=0), cut.max(axis=0)
    return ((lo[0] + hi[0]) / 2, (hi[0] - lo[0]) / 2, (lo[2] + hi[2]) / 2, (hi[2] - lo[2]) / 2)


def world(points) -> list[Vector]:
    """Canvas points as world vectors."""
    return [px(*p) for p in points]


__all__ = ["Base", "MODEL", "PX", "build_object", "drape", "part_object",
           "ring_profile", "smooth", "vertex_normals", "world"]
