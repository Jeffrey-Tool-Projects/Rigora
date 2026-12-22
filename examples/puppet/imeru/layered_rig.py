"""Rig the separated parts of Imeru.

The parts come from a 3D model, and so does their motion: every mesh vertex looks up the
model's depth, and a head or body turn moves it by what rotating that point in 3D would.
Eyes, mouth and lids use the model's own facial shape keys the same way. Only swaying hair
and cloth, breathing and the arm joints are authored here.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image

from rig import physics
from rigora.puppet.document import (
    Deformer,
    Drawable,
    HitArea,
    Parameter,
    ParameterKey,
    Part,
    PuppetDocument,
)
from rigora.puppet.standard_params import standard_parameters

PARTS = Path(__file__).resolve().parent / "artwork" / "parts"
WIDTH, HEIGHT = 1024, 1536
#: Empty canvas above and below her, so no combination of movements leaves the picture.
MARGIN = 64
CX = 512.0
TURN_X, TURN_Y, TURN_Z = (math.radians(a) for a in (17.0, 12.0, 8.0))
#: The point the head turns about: canvas x, y (middle of the head) and depth.
HEAD_CENTRE = (CX, 196.0, -6.0)
NECK_Y = 288.0
CROWN_DEPTH = 34.0
BODY_YAW, BODY_SWAY, BODY_LEAN = math.radians(6.0), 9.0, math.radians(0.7)
ARM_RAISE, ARM_BEND = math.radians(38.0), math.radians(126.0)

#: Every part from back to front, with the spacing of its mesh in canvas pixels.
ORDER: tuple[tuple[str, float], ...] = (
    ("hair_back", 16), ("hair_long_r", 12), ("hair_long_l", 12), ("body_back", 24),
    ("body", 16), ("upper_arm_r", 16), ("upper_arm_l", 16), ("jacket", 14),
    ("hand_r", 24), ("hand_l", 24), ("hand_open_r", 24), ("hand_open_l", 24),
    ("forearm_r", 16), ("forearm_l", 16), ("ribbon", 10), ("mouth_inside", 8),
    ("eye_white", 10), ("iris_r", 10), ("iris_l", 10), ("highlight_r", 10),
    ("highlight_l", 10), ("face", 0), ("fringe_shadow", 8), ("cheek_r", 8), ("cheek_l", 8),
    ("lash_r", 2.5), ("lash_l", 2.5), ("smile_r", 2.5), ("smile_l", 2.5), ("earrings", 10),
    ("side_r", 10), ("side_l", 10), ("bangs", 9), ("forelock", 9), ("ahoge", 9),
    ("hairpin", 12), ("brow_r", 4), ("brow_l", 4),
)
#: Parts that show another part's picture.
SAME_PICTURE = {"smile_r": "lash_r", "smile_l": "lash_l"}
#: Parts lying on the face: they move with its surface, so nothing slides off the eyes.
ON_FACE = ("mouth_inside", "eye_white", "iris_r", "iris_l", "highlight_r", "highlight_l",
           "face", "fringe_shadow", "cheek_r", "cheek_l", "lash_r", "lash_l", "smile_r",
           "smile_l", "brow_r", "brow_l")
HAIR = ("hair_back", "hair_long_r", "hair_long_l", "side_r", "side_l", "bangs", "forelock",
        "ahoge", "hairpin", "earrings")
ARMS = {side: tuple(f"{part}_{side}" for part in ("upper_arm", "forearm", "hand", "hand_open"))
        for side in ("r", "l")}
#: The face's mesh is fine where it folds: canvas ranges and spacing, along x and y.
FACE_COLUMNS = ((408, 440, 8), (440, 584, 3), (584, 620, 8))
FACE_ROWS = ((64, 160, 10), (160, 216, 2.75), (216, 230, 5), (230, 262, 2), (262, 292, 7))


def ramp(x, low: float, high: float):
    """0 below *low*, 1 above *high*, a smooth step between."""
    t = np.clip((np.asarray(x, float) - low) / (high - low), 0.0, 1.0)
    return t * t * (3 - 2 * t)


class Maps:
    """The model's depth and shape keys, read at any canvas point."""

    def __init__(self, path: Path = PARTS / "parts.npz"):
        with np.load(path, allow_pickle=False) as data:
            self.data = {name: data[name].astype(float) for name in data.files}
        self._smooth: dict[tuple[str, float], np.ndarray] = {}

    def joint(self, name: str) -> tuple[float, float]:
        """A joint of the model on the canvas."""
        x, y = self.data[f"joint/{name}"][:2]
        return float(x), float(y)

    def bounds(self, part: str) -> np.ndarray:
        """The canvas rectangle a part's picture covers."""
        return self.data[f"{part}/bounds"]

    def depth(self, part: str, points: np.ndarray, blur: float) -> np.ndarray:
        """The model's depth at *points*, averaged over about *blur* canvas pixels.

        The averaging rounds off steps in depth, which a flat picture would tear at.
        """
        x0, y0, step = self.data[f"{part}/box"]
        key = (part, blur)
        if key not in self._smooth:
            self._smooth[key] = _blur(self.data[f"{part}/depth"], blur / step)
        return _bilinear(self._smooth[key][..., None], points, x0, y0, step)[:, 0]

    def key(self, part: str, name: str, points: np.ndarray) -> np.ndarray:
        """How the shape key *name* moves *points* of *part*, as (dx, dy)."""
        x0, y0, step = self.data[f"{part}/key_box"]
        return _bilinear(self.data[f"{part}/key/{name}"], points, x0, y0, step)


def _bilinear(grid: np.ndarray, points: np.ndarray, x0, y0, step) -> np.ndarray:
    u = np.clip((points[:, 0] - x0) / step, 0, grid.shape[1] - 1.001)
    v = np.clip((points[:, 1] - y0) / step, 0, grid.shape[0] - 1.001)
    i, j = u.astype(int), v.astype(int)
    s, t = (u - i)[:, None], (v - j)[:, None]
    return ((grid[j, i] * (1 - s) + grid[j, i + 1] * s) * (1 - t)
            + (grid[j + 1, i] * (1 - s) + grid[j + 1, i + 1] * s) * t)


def _blur(grid: np.ndarray, sigma: float) -> np.ndarray:
    reach = max(1, int(3 * sigma))
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / max(sigma, 1e-3)) ** 2)
    kernel /= kernel.sum()
    out = np.pad(grid, reach, mode="edge")
    out = np.apply_along_axis(lambda row: np.convolve(row, kernel, "valid"), 0, out)
    return np.apply_along_axis(lambda row: np.convolve(row, kernel, "valid"), 1, out)


# ---- meshes ---------------------------------------------------------------------------------
def _lines(low: float, high: float, spacing: float) -> np.ndarray:
    return np.linspace(low, high, max(2, int(round((high - low) / spacing)) + 1))


def _face_lines(ranges, low: float, high: float) -> np.ndarray:
    lines = np.concatenate([_lines(a, b, spacing) for a, b, spacing in ranges])
    lines = np.unique(np.clip(lines, low, high))
    return np.unique(np.concatenate([[low], lines, [high]]))


def mesh(name: str, maps: Maps, spacing: float, order: int, picture: str) -> Drawable:
    """A grid over the drawn pixels of a part (the canvas has no margin yet)."""
    x0, y0, x1, y1 = maps.bounds(picture)
    if name == "face":
        xs, ys = _face_lines(FACE_COLUMNS, x0, x1), _face_lines(FACE_ROWS, y0, y1)
    else:
        xs, ys = _lines(x0, x1, spacing), _lines(y0, y1, spacing)
    with Image.open(PARTS / f"{picture}.png") as image:
        alpha = np.asarray(image.convert("RGBA"))[..., 3]
    scale = alpha.shape[1] / (x1 - x0)
    columns = np.round((xs - x0) * scale).astype(int)
    rows = np.round((ys - y0) * scale).astype(int)
    index: dict[tuple[int, int], int] = {}
    vertices, indices = [], []

    def vertex(i: int, j: int) -> int:
        if (i, j) not in index:
            index[i, j] = len(vertices)
            vertices.append((float(xs[i]), float(ys[j])))
        return index[i, j]

    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            if alpha[rows[j]:rows[j + 1] + 1, columns[i]:columns[i + 1] + 1].max() > 8:
                a, b = vertex(i, j), vertex(i + 1, j)
                c, d = vertex(i + 1, j + 1), vertex(i, j + 1)
                indices += [a, b, c, a, c, d]
    return Drawable(
        id=name, texture=f"textures/{picture}.png", vertices=vertices, indices=indices,
        uvs=[((x - x0) / (x1 - x0), (y - y0) / (y1 - y0)) for x, y in vertices],
        draw_order=order * 10)


# ---- authoring helpers ----------------------------------------------------------------------
def points_of(drawable: Drawable) -> np.ndarray:
    """The rest vertices as an array."""
    return np.asarray(drawable.vertices, float)


def morph(drawable: Drawable, parameter: str, low=None, high=None) -> None:
    """Move the vertices by *low* / *high* (dx, dy) at the ends of *parameter*."""
    entry: dict = {"parameter": parameter}
    for name, delta in (("delta_at_min", low), ("delta_at_max", high)):
        if delta is not None:
            entry[name] = np.round(np.asarray(delta, float), 3).tolist()
    drawable.vertex_morphs = [*(drawable.vertex_morphs or []), entry]


def sway(drawable: Drawable, parameter: str, dx, dy) -> None:
    """A movement that is mirrored between the two ends of *parameter*."""
    count = len(drawable.vertices)
    delta = np.stack([np.broadcast_to(np.asarray(v, float), (count,)) for v in (dx, dy)], 1)
    morph(drawable, parameter, -delta, delta)


def fade(drawable: Drawable, parameter: str, *stops: tuple[float, float]) -> None:
    """Fade the part along *parameter*: ``(value, alpha)`` stops."""
    drawable.opacity_keys = [*(drawable.opacity_keys or []), {
        "parameter": parameter, "stops": [{"value": v, "alpha": a} for v, a in stops]}]


# ---- head -----------------------------------------------------------------------------------
def head_share(name: str, y: np.ndarray) -> np.ndarray:
    """How much of the head's movement each point takes: long hair trails, the neck eases."""
    if name in ("hair_long_r", "hair_long_l", "hair_back"):
        return 1.0 - 0.82 * ramp(y, 215.0, 470.0)
    if name in ("side_r", "side_l"):
        return 1.0 - 0.3 * ramp(y, 215.0, 345.0)
    if name in ("body", "body_back"):
        return 0.75 * (1.0 - ramp(y, 246.0, 304.0))
    return np.ones(len(y))


def turned(points: np.ndarray, depth: np.ndarray, yaw: float, pitch: float) -> np.ndarray:
    """Where the head's points go when it turns by *yaw* and nods up by *pitch*, as (dx, dy)."""
    cx, cy, cz = HEAD_CENTRE
    x, y, z = points[:, 0] - cx, points[:, 1] - cy, depth - cz
    dx = x * (math.cos(yaw) - 1.0) + z * math.sin(yaw)
    dy = y * (math.cos(pitch) - 1.0) - z * math.sin(pitch)
    return np.stack([dx, dy], 1)


def head_depth(name: str, points: np.ndarray, maps: Maps) -> np.ndarray:
    """How far in front of the head's middle each point of a part is taken to be."""
    if name in ("body", "body_back", "hit_head"):
        return np.zeros(len(points))
    if name in ON_FACE:
        return maps.depth("face", points, 16.0)
    depth = maps.depth(name, points, 14.0)
    if name in ("hair_back", "hair_long_r", "hair_long_l"):
        # The crown of the back hair nods with the fringe, which hides where it is cut.
        crown = 1.0 - ramp(points[:, 1], 90.0, 190.0)
        depth = depth * (1.0 - crown) + CROWN_DEPTH * crown
    return depth


def head_motion(drawable: Drawable, name: str, maps: Maps) -> None:
    """The three head angles."""
    points = points_of(drawable)
    share = head_share(name, points[:, 1])[:, None]
    depth = head_depth(name, points, maps)
    morph(drawable, "ParamAngleX", turned(points, depth, -TURN_X, 0.0) * share,
          turned(points, depth, TURN_X, 0.0) * share)
    morph(drawable, "ParamAngleY", turned(points, depth, 0.0, -TURN_Y) * share,
          turned(points, depth, 0.0, TURN_Y) * share)
    relative = points - (CX, NECK_Y)
    ends = []
    for angle in (-TURN_Z, TURN_Z):
        c, s = math.cos(angle), math.sin(angle)
        ends.append((relative @ np.array([[c, s], [-s, c]]) - relative) * share)
    morph(drawable, "ParamAngleZ", *ends)


# ---- body -----------------------------------------------------------------------------------
def body_motion(drawable: Drawable, name: str, maps: Maps) -> None:
    """Turning, bowing and leaning of the torso, and breathing."""
    points = points_of(drawable)
    x, y = points.T
    upper = 1.0 - ramp(y, 540.0, 900.0)
    depth = np.zeros(len(points))
    if name in ("body", "jacket", "body_back"):
        depth = maps.depth(name, points, 18.0)
    if name.startswith(("upper_arm", "forearm", "hand", "ribbon")):
        upper = np.ones(len(points))        # the whole arm hangs from the shoulder
    sway(drawable, "ParamBodyAngleX", (BODY_SWAY + depth * math.sin(BODY_YAW)) * upper, 0.0)
    sway(drawable, "ParamBodyAngleY", 0.0, -4.0 * upper)
    sway(drawable, "ParamBodyAngleZ", -(y - 1490.0) * BODY_LEAN, (x - CX) * BODY_LEAN)
    lift = 1.0 - ramp(y, 430.0, 580.0) if name in ("body", "jacket") else np.ones(len(points))
    if name in ("hair_long_r", "hair_long_l", "hair_back"):
        lift = 1.0 - ramp(y, 300.0, 560.0)
    chest = np.exp(-(((y - 410.0) / 70.0) ** 2)) if name in ("body", "jacket") else 0.0
    sway(drawable, "ParamBreath", (x - CX) * 0.010 * chest, -2.2 * lift)


# ---- face -----------------------------------------------------------------------------------
def eye_motion(drawable: Drawable, name: str, maps: Maps) -> None:
    """Blinking, smiling eyes and gaze."""
    points = points_of(drawable)
    if name in ("face", "fringe_shadow"):
        for side in ("r", "l"):
            if name == "face":
                morph(drawable, f"ParamEye{side.upper()}Open",
                      low=maps.key("face", f"blink_{side}", points))
                morph(drawable, f"ParamEye{side.upper()}Smile",
                      high=maps.key("face", f"joy_{side}", points))
        return
    side = name[-1]
    smile = f"ParamEye{side.upper()}Smile"
    if name.startswith(("lash", "smile")):
        lash = f"lash_{side}"
        morph(drawable, smile, high=maps.key(lash, f"joy_{side}", points))
        if name.startswith("lash"):
            morph(drawable, f"ParamEye{side.upper()}Open",
                  low=maps.key(lash, f"blink_{side}", points))
            fade(drawable, smile, (0.0, 1.0), (0.9, 1.0), (0.95, 0.0), (1.0, 0.0))
        else:       # a smiling eye is already shut, so it ignores the blink
            fade(drawable, smile, (0.0, 0.0), (0.9, 0.0), (0.95, 1.0), (1.0, 1.0))
    elif name.startswith(("iris", "highlight")):
        follow = 1.0 if name.startswith("iris") else 0.8
        sway(drawable, "ParamEyeBallX", 6.0 * follow, 0.0)
        sway(drawable, "ParamEyeBallY", 0.0, -4.0 * follow)


def brow_motion(drawable: Drawable, side: str) -> None:
    """Raising, tilting and arching of a brow."""
    points = points_of(drawable)
    x = points[:, 0]
    prefix = f"ParamBrow{side.upper()}"
    toward_nose = 1.0 if side == "r" else -1.0
    inner = (x - x.min()) / np.ptp(x)
    if side == "l":
        inner = 1.0 - inner
    sway(drawable, f"{prefix}Y", 0.0, -5.0)
    sway(drawable, f"{prefix}X", 2.5 * toward_nose, 0.0)
    sway(drawable, f"{prefix}Angle", 0.0, -6.0 * inner + 2.0 * (1.0 - inner))
    sway(drawable, f"{prefix}Form", 0.0, -2.5 * np.sin(np.pi * inner))


def mouth_motion(drawable: Drawable, maps: Maps) -> None:
    """Close the lips the face was painted with open, and let the parameters part them."""
    points = points_of(drawable)
    lip = points.copy()         # the middle of the upper lip is read below its painted edge
    middle = (np.abs(points[:, 0] - CX) < 5.0) & (points[:, 1] > 235.0) & (points[:, 1] < 239.0)
    lip[middle, 1] = 239.0
    opened = maps.key("face", "mouth_a", lip)
    x, y = points[:, 0] - CX, points[:, 1]
    corner = np.clip(np.abs(x) / 13.0, 0.0, 1.4) ** 2
    near = np.exp(-(((y - 241.0) / 11.0) ** 2)) * np.clip((30.0 - np.abs(x)) / 14.0, 0.0, 1.0)
    drawable.vertices = [tuple(p) for p in (points - opened).tolist()]
    morph(drawable, "ParamMouthOpenY", high=opened)
    widen = np.sign(x) * np.clip(np.abs(x) / 13.0, 0.0, 1.0) * near
    morph(drawable, "ParamMouthForm",
          np.stack([-1.5 * widen, (3.2 * corner - 1.0) * near], 1),
          np.stack([2.2 * widen, (-3.0 * corner + 0.8) * near], 1))


# ---- hair and cloth -------------------------------------------------------------------------
def dangle(drawable: Drawable, name: str) -> None:
    """The swing the physics chains drive."""
    points = points_of(drawable)
    y = points[:, 1]
    if name in ("bangs", "forelock"):
        loose = ramp(y, 84.0, 250.0) ** 1.3
        sway(drawable, "ParamHairFront", 8.0 * loose, 0.0)
    elif name == "ahoge":
        loose = np.clip(np.abs(points[:, 0] - CX) / 100.0, 0.0, 1.0) ** 1.5
        sway(drawable, "ParamHairFront", 7.0 * loose, 3.0 * loose * np.sign(points[:, 0] - CX))
    elif name in ("side_r", "side_l"):
        loose = ramp(y, 120.0, 345.0) ** 1.3
        sway(drawable, "ParamHairSide", 15.0 * loose, 0.0)
    elif name == "earrings":
        sway(drawable, "ParamHairSide", 4.0 * ramp(y, 222.0, 258.0), 0.0)
    elif name in ("hair_long_r", "hair_long_l", "hair_back"):
        loose = ramp(y, 180.0, 600.0) ** 1.3 * (0.45 if name == "hair_back" else 1.0)
        curl = np.sin((y - 200.0) / 95.0) * 5.0 * loose
        sway(drawable, "ParamHairBack", 34.0 * loose + curl, -4.0 * loose)
    elif name == "ribbon":
        loose = ramp(y, 410.0, 540.0)
        sway(drawable, "ParamHairSide", 12.0 * loose, -2.0 * loose)


# ---- arms -----------------------------------------------------------------------------------
def arm_deformers(maps: Maps) -> tuple[list[Deformer], list[Parameter]]:
    """Two joints per arm: the elbow turns first, then the shoulder carries the whole arm."""
    deformers, shoulders, parameters = [], [], []
    for side, sign in (("r", 1.0), ("l", -1.0)):
        upper, *lower = ARMS[side]
        carried = [upper, *lower, *(["ribbon"] if side == "l" else [])]
        deformers.append(Deformer(
            id=f"elbow_{side}", type="rotation", parent=None, drawables=list(lower),
            form={"anchor": list(maps.joint(f"elbow_{side}")), "angle": 0.0}))
        shoulders.append(Deformer(
            id=f"shoulder_{side}", type="rotation", parent=None, drawables=carried,
            form={"anchor": list(maps.joint(f"shoulder_{side}")), "angle": 0.0}))
        for suffix, joint, angle in (("A", "shoulder", ARM_RAISE), ("B", "elbow", ARM_BEND)):
            parameters.append(Parameter(
                id=f"ParamArm{side.upper()}{suffix}", min=0.0, max=1.0, default=0.0,
                keys=[ParameterKey(value=v, forms={f"{joint}_{side}": {"angle": v * sign * angle}})
                      for v in (0.0, 1.0)]))
    return deformers + shoulders, parameters


def hands(doc: PuppetDocument) -> None:
    """A relaxed hand while the arm hangs, an open palm once the elbow has bent."""
    for side in ("r", "l"):
        bend = f"ParamArm{side.upper()}B"
        fade(doc.drawable(f"hand_{side}"), bend, (0.0, 1.0), (0.25, 1.0), (0.4, 0.0), (1.0, 0.0))
        fade(doc.drawable(f"hand_open_{side}"), bend, (0.0, 0.0), (0.25, 0.0), (0.4, 1.0),
             (1.0, 1.0))


# ---- assembly -------------------------------------------------------------------------------
def _authors(name: str, maps: Maps) -> list[Callable[[Drawable], None]]:
    """Every movement a part takes part in, in the order they are written."""
    steps: list[Callable[[Drawable], None]] = []
    if name == "face":
        steps.append(lambda d: mouth_motion(d, maps))
    if name == "face" or name.startswith(("lash", "smile", "iris", "highlight")):
        steps.append(lambda d: eye_motion(d, name, maps))
    if name.startswith("brow"):
        steps.append(lambda d: brow_motion(d, name[-1]))
    if name in ON_FACE or name in HAIR or name in ("body", "body_back"):
        steps.append(lambda d: head_motion(d, name, maps))
    steps.append(lambda d: body_motion(d, name, maps))
    steps.append(lambda d: dangle(d, name))
    return steps


def _hit_boxes(maps: Maps) -> list[Drawable]:
    """Invisible rectangles that tell a tap on the head from one on the body."""
    out = []
    for name, (x0, y0, x1, y1) in (("hit_head", (396, 40, 628, 286)),
                                   ("hit_body", (396, 296, 628, 700))):
        box = Drawable(
            id=name, texture="textures/jacket.png", indices=[0, 1, 2, 0, 2, 3],
            vertices=[(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)], opacity=0.0, draw_order=1000)
        if name == "hit_head":
            head_motion(box, name, maps)
        body_motion(box, name, maps)
        out.append(box)
    return out


def _groups(doc: PuppetDocument) -> list[Part]:
    names = [d.id for d in doc.drawables]
    groups = {
        "HairBack": ("hair_back", "hair_long_r", "hair_long_l"),
        "Body": ("body_back", "body", "jacket"),
        "Arms": (*ARMS["r"], *ARMS["l"], "ribbon"),
        "Face": ("face", "fringe_shadow", "cheek_r", "cheek_l", "earrings"),
        "Eyes": ("eye_white", "iris_r", "iris_l", "highlight_r", "highlight_l", "lash_r",
                 "lash_l", "smile_r", "smile_l"),
        "Brows": ("brow_r", "brow_l"),
        "Mouth": ("mouth_inside",),
        "HairFront": ("side_r", "side_l", "bangs", "forelock", "ahoge", "hairpin"),
        "HitAreas": ("hit_head", "hit_body"),
    }
    return [Part(id=key, drawables=[n for n in names if n in members])
            for key, members in groups.items()]


def _add_margin(doc: PuppetDocument) -> None:
    for drawable in doc.drawables:
        drawable.vertices = [(x, y + MARGIN) for x, y in drawable.vertices]
    for deformer in doc.deformers:
        x, y = deformer.form["anchor"]
        deformer.form["anchor"] = [x, y + MARGIN]


def build() -> PuppetDocument:
    """The rigged character, without its motions and expressions."""
    maps = Maps()
    doc = PuppetDocument(size=(WIDTH, HEIGHT + 2 * MARGIN))
    doc.parameters = standard_parameters()
    for order, (name, spacing) in enumerate(ORDER):
        picture = SAME_PICTURE.get(name, name)
        drawable = mesh(name, maps, spacing, order, picture)
        doc.textures[drawable.texture] = (PARTS / f"{picture}.png").read_bytes()
        for author in _authors(name, maps):
            author(drawable)
        doc.drawables.append(drawable)
    for side in ("r", "l"):
        fade(doc.drawable(f"cheek_{side}"), "ParamCheek", (0.0, 0.0), (1.0, 0.9))
    hands(doc)
    doc.drawables += _hit_boxes(maps)
    doc.deformers, extra = arm_deformers(maps)
    doc.parameters += extra
    doc.physics_rigs = physics()
    doc.parts = _groups(doc)
    doc.hit_areas = [HitArea(id="Head", drawables=["hit_head"], motion="TapHead"),
                     HitArea(id="Body", drawables=["hit_body"], motion="TapBody")]
    _add_margin(doc)
    return doc
