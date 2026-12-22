"""Imeru's hair: the CC0 fringe in her colours, and long wavy locks modelled here.

Every lock is its own object, so each gets its own ink line. All of them are lit with the
normals of one smooth ball and column (``normals.py``), which makes the mass fall into
light and shade as a single shape.
"""
from __future__ import annotations

import math

import numpy as np

from base import Base
from common import CX, bez, resample
from geo import ellipsoid, star, torus, tube
from normals import blend_fields, borrow, column_field, ellipsoid_field
from ornament import GOLD_LINE, gold
from toon import Rim, add_outline, toon

HAIR, HAIR_SHADE, HAIR_DEEP, HAIR_LINE = "#2B5D70", "#173A4C", "#0E2433", "#081420"
IVORY, IVORY_SHADE, IVORY_DEEP, IVORY_LINE = "#FBF0D8", "#D2C0A4", "#A8957F", "#54463F"
SHINE = "#7FB9C2"
#: Head centre and radius on the canvas.
HEAD = (CX, 158.0, 0.0)
RADIUS = 96.0

HEAD_FIELD = ellipsoid_field((CX, 160.0, -10.0), (110.0, 112.0, 105.0))
BACK_FIELD = blend_fields(ellipsoid_field((CX, 420.0, -160.0), (230.0, 420.0, 170.0)),
                          column_field(CX, -160.0, 230.0, 170.0), 300.0, 520.0)
#: Locks of the CC0 hair (their numbers in ``hair/lock``) that make the fringe.
FRINGE = range(4, 20)


def material(name: str, *, shine: bool = True, deep: bool = False):
    """Midnight-teal hair; *deep* is the unlit inside of the mass."""
    if deep:
        return toon(name, HAIR_SHADE, HAIR_DEEP, deep="#0A1A26", split=0.6, occlusion=0.6)
    streak = {"y": 118.0, "bend": 34.0, "spread": 92.0, "half": 5.5, "jitter": 9.0,
              "edge": 0.9, "colour": SHINE, "strength": 0.8}
    return toon(name, HAIR, HAIR_SHADE, deep=HAIR_DEEP, split=0.45, deep_split=0.14,
                rim=Rim("#7FC0C6", 0.88, 0.16), occlusion=0.75,
                strands={"lines": ((-0.42, 0.06), (0.3, 0.05)), "jitter": 0.4, "strength": 0.75},
                streak=streak if shine else None)


def ivory():
    """The single warm ivory forelock."""
    return toon("forelock", IVORY, IVORY_SHADE, deep=IVORY_DEEP, split=0.4, deep_split=0.1,
                occlusion=0.6, strands={"lines": ((-0.3, 0.05), (0.35, 0.05)), "jitter": 0.2,
                                        "strength": 0.6})


def fringe(base: Base, add) -> None:
    """The fringe: smooth locks swept along the paths and widths of the CC0 hairstyle's."""
    points, numbers = base.verts("hair"), base.raw["hair/lock"]
    mat = material("fringe")
    for number in FRINGE:
        path, widths = _centre_line(points[numbers == number])
        obj = tube(f"fringe_{number}", path, [(w, w * 0.42) for w in widths], mat, segments=18)
        borrow(obj, HEAD_FIELD)
        add_outline(obj, HAIR_LINE, 1.5)
        add("bangs", obj)


#: Half width, in pixels, below which an imported lock is only a thread.
THREAD = 2.6


def _centre_line(points: np.ndarray, bins: int = 14, samples: int = 44):
    """The path down the middle of an imported lock and its half width along the way."""
    y = points[:, 1]
    edges = np.linspace(y.min(), y.max(), bins + 1)
    centres, widths = [], []
    for lo, hi in zip(edges, edges[1:], strict=False):
        near = points[(y >= lo - 2) & (y <= hi + 2)]
        if len(near) < 2:
            continue
        low, high = near.min(axis=0), near.max(axis=0)
        centres.append(((low[0] + high[0]) / 2, (lo + hi) / 2, (low[2] + high[2]) / 2 + 3))
        widths.append((high[0] - low[0]) / 2)
    centres, widths = _soften(centres), np.array(_soften(widths))
    # End where the imported lock thins to a thread: only its ink line would show there.
    last = max(4, int(np.nonzero(widths > THREAD)[0].max()) + 1)
    path = resample(_spline(centres[:last + 1]), samples)
    s = np.linspace(0, 1, samples)
    width = np.interp(s, np.linspace(0, 1, len(widths[:last + 1])), widths[:last + 1])
    taper = np.minimum(1.0, np.maximum(0.0, (1.0 - s) / 0.4)) ** 0.7
    width = np.maximum(width, 3.2)
    return path, np.maximum(width * taper * np.minimum(1.0, 0.12 + s * 5), 0.0).tolist()


def _soften(values, rounds: int = 2) -> list:
    out = np.asarray(values, float)
    for _ in range(rounds):
        middle = (out[:-2] + 2 * out[1:-1] + out[2:]) / 4
        out = np.concatenate([out[:1], middle, out[-1:]])
    return [tuple(v) if np.ndim(v) else float(v) for v in out]


def lock(name: str, curve, width: float, mat, *, flat: float = 0.4, root: float = 0.35,
         belly: float = 0.35, n: int = 48, field=BACK_FIELD, line: float = 1.6,
         colour: str = HAIR_LINE):
    """One tapering lock along a 3D curve ``[(x, y, depth), ...]``."""
    path = resample(curve, n)
    radii = []
    for i in range(n):
        s = i / (n - 1)
        if s < belly:
            shape = root + (1 - root) * math.sin(s / belly * math.pi / 2)
        else:
            shape = math.cos((s - belly) / (1 - belly) * math.pi / 2) ** 0.8
        radii.append((width * shape, width * shape * flat))
    obj = tube(name, path, radii, mat, segments=16)
    borrow(obj, field)
    add_outline(obj, colour, line)
    return obj


def fall(side: int, tip, swing: float, turns: float, depth: tuple[float, float],
         phase: float = 0.0, spread: float = 1.0):
    """A long lock: from the crown over the curve of the head, then waving down to *tip*."""
    start = [(CX + side * dx * spread, y) for dx, y in ((22, 66), (74, 84), (102, 134),
                                                        (108, 200))]
    out = [(x, y, depth[0]) for x, y in start]
    x0, y0 = start[-1]
    for k in range(1, 9):
        s = k / 8
        sway = swing * s ** 0.7 * math.sin(phase + turns * 2 * math.pi * s)
        ease = s ** 1.25
        out.append((x0 + (tip[0] - x0) * ease + sway, y0 + (tip[1] - y0) * s,
                    depth[0] + (depth[1] - depth[0]) * s))
    return _spline(out)


#: Long locks behind her: (tip x, tip y, half width, swing, turns, phase).
LONG_RIGHT = ((402, 372, 15, 8, 1.0, 0.4), (366, 430, 17, 11, 1.0, 0.9),
              (326, 486, 19, 14, 1.1, 1.4), (300, 540, 20, 16, 1.2, 0.6),
              (344, 566, 23, 16, 1.2, 1.7), (380, 584, 24, 14, 1.1, 0.8),
              (420, 590, 25, 12, 1.0, 2.0))
LONG_LEFT = ((626, 340, 14, 8, 1.0, 2.6), (654, 392, 15, 11, 1.0, 3.4),
             (684, 446, 16, 13, 1.1, 2.9), (650, 492, 19, 13, 1.1, 3.6),
             (616, 520, 21, 11, 1.0, 3.0))
MIDDLE = ((452, 572, 30, 9), (500, 560, 30, 8), (548, 548, 30, 8), (592, 524, 28, 9))


def back_hair(add) -> None:
    """Three layers behind the body: the inside of the mass and the locks on either side."""
    inside, outer = material("hair_inside", deep=True), material("hair_long", shine=False)
    crown = ellipsoid("hair_crown", (CX, 156, -22), (101, 104, 84), material("hair_crown"),
                      segments=48)
    borrow(crown, HEAD_FIELD)
    add_outline(crown, HAIR_LINE, 1.6)
    add("hair_back", crown)
    for k, (tx, ty, width, swing) in enumerate(MIDDLE):
        side = -1 if tx < CX else 1
        curve = fall(side, (tx, ty), swing, 1.0, (-70, -90), k * 0.9, spread=0.62)
        add("hair_back", lock(f"middle_{k}", curve, width, inside, root=0.8))
    for layer, rows, side in (("hair_long_r", LONG_RIGHT, -1), ("hair_long_l", LONG_LEFT, 1)):
        for k, (tx, ty, width, swing, turns, phase) in enumerate(rows):
            depth = (-14 - 7 * k, -58 - 4 * k)
            curve = fall(side, (tx, ty), swing, turns, depth, phase, spread=1.02 - 0.045 * k)
            add(layer, lock(f"{layer}_{k}", curve, width, outer, root=0.1, belly=0.42))


def side_locks(add) -> None:
    """The locks framing her face, in front of the ears and shoulders."""
    mat = material("hair_side")
    rows = (((52, 72), (112, 104), (100, 220), (108, 322), 13.0, 34),
            ((60, 78), (114, 130), (92, 220), (90, 292), 9.0, 46),
            ((50, 74), (120, 100), (122, 220), (132, 276), 9.0, 22))
    for side, sign in (("r", -1), ("l", 1)):
        for k, (a, b, c, d, width, depth) in enumerate(rows):
            stretch = 1.0 if side == "r" else 0.9
            curve = [(CX + sign * x, 72 + (y - 72) * stretch,
                      depth * min(1.0, (y - 60) / 90.0)) for x, y in bez(a, b, c, d, 40)]
            add(f"side_{side}", lock(f"side_{side}_{k}", curve, width, mat, field=HEAD_FIELD,
                                     root=0.12, belly=0.4))


def forelock(add) -> None:
    """The ivory lock sweeping from the parting past her left eye."""
    curve = [(522, 66, 66), (546, 74, 92), (564, 100, 106), (573, 134, 110), (580, 168, 104),
             (592, 200, 90), (612, 222, 76)]
    dense = resample(_spline(curve), 60)
    obj = lock("forelock", dense, 10.0, ivory(), field=HEAD_FIELD, colour=IVORY_LINE,
               belly=0.45, root=0.15)
    add("forelock", obj)
    thin = [(524, 66, 60), (556, 76, 84), (580, 108, 96), (590, 150, 94), (594, 190, 84),
            (590, 236, 74)]
    add("forelock", lock("forelock_thin", resample(_spline(thin), 50), 5.0, ivory(),
                         field=HEAD_FIELD, colour=IVORY_LINE, belly=0.5, line=1.3))


def _spline(points, per: int = 10):
    """A Catmull-Rom curve through 3D *points*."""
    pts = [np.array(p, float) for p in points]
    pts = [2 * pts[0] - pts[1], *pts, 2 * pts[-1] - pts[-2]]
    out = []
    for p0, p1, p2, p3 in zip(pts, pts[1:], pts[2:], pts[3:], strict=False):
        for k in range(per):
            s = k / per
            out.append(tuple(0.5 * (2 * p1 + (p2 - p0) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3)
                                    * s * s + (3 * p1 - p0 - 3 * p2 + p3) * s ** 3)))
    return [*out, tuple(pts[-2])]


def ahoge(add) -> None:
    """Two loose strands arching over the crown."""
    mat = material("ahoge", shine=False)
    for k, points in enumerate((
            [(512, 66, 40), (490, 46, 40), (456, 44, 34), (428, 64, 26), (408, 98, 16)],
            [(518, 66, 40), (542, 48, 40), (568, 52, 34), (588, 74, 24)])):
        add("ahoge", lock(f"ahoge_{k}", resample(_spline(points), 40), 3.4, mat,
                          field=HEAD_FIELD, belly=0.3, line=1.2))


def hairpin(add) -> None:
    """The brass compass pinned beside the forelock."""
    x, y, depth = 596.0, 128.0, 122.0
    ring = torus("pin_ring", (x, y, depth), 14, 2.7, gold(), tilt=0.15)
    add_outline(ring, GOLD_LINE, 1.1)
    add("hairpin", ring)
    needle = star("pin_star", (x, y, depth + 2), 19, 4.5, 5, gold(), points=4)
    add_outline(needle, GOLD_LINE, 1.0)
    add("hairpin", needle)
    for k, (dx, dy) in enumerate(((-3, -21), (4, 21))):
        bead = ellipsoid(f"pin_bead_{k}", (x + dx, y + dy, depth), (3.6, 3.6, 3.6), gold(),
                         segments=14)
        add_outline(bead, GOLD_LINE, 0.9)
        add("hairpin", bead)


def build(base: Base, add) -> None:
    """Every layer of hair."""
    fringe(base, add)
    back_hair(add)
    side_locks(add)
    forelock(add)
    ahoge(add)
    hairpin(add)
