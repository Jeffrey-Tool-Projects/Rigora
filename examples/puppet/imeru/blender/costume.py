"""Imeru's clothes, modelled over the CC0 base body.

Close-fitting pieces are the body's own surface pushed outwards and smoothed; flat pieces
(jacket fronts, lapels, straps, the hip drape) are outlines in canvas pixels draped over
that surface; the bishop sleeves and the shoes start from the CC0 clothes.
"""
from __future__ import annotations

import math
from collections import Counter

import numpy as np

from base import Base, drape, part_object, ring_profile
from common import CX, bez, chain, resample, smoothstep, to_px
from geo import sheet, star, torus, tube
from lightmap import INK
from ornament import GOLD_LINE, button, gold
from toon import Gloss, Rim, flat, toon
from toon import add_outline as _hull

IVORY = ("#F6EAD2", "#CDBB9E", "#A08E7A", "#4B3E3C")
TEAL = ("#23525C", "#17363F", "#0F2430", "#0B1720")
CHARCOAL = ("#433A47", "#2C2632", "#1D1922", "#121017")
PLUM = ("#66505A", "#463741", "#31272F", "#1C161C")
LEATHER = ("#4E3A38", "#33262A", "#211A1E", "#130F12")
RUST = ("#E0633C", "#A83E2E", "#742A28", "#3C1A1C")

SHOULDER_X = 96.0


def add_outline(obj, colour: str, width: float) -> None:
    """An ink line that stays put on hard edges (cut hems, straps, buckles)."""
    _hull(obj, colour, width, even=False)


def ink_edge(name: str, outline, depth, colour: str, width: float):
    """The ink line of a flat piece: a cord along its outline, just proud of the cloth."""
    closed = [*outline, outline[0]]
    points = resample(closed, max(24, int(sum(math.dist(a, b) for a, b in
                                              zip(closed, closed[1:], strict=False)) / 3)))
    path = [(x, y, depth(x, y) + 1.2) for x, y in points]
    return tube(f"{INK}{name}", path, [(width * 0.62, width * 0.62)] * len(path),
                flat(f"{INK}{name}", colour), segments=8, cap=False)


def _open_edges(mesh) -> dict[int, list[int]]:
    """The neighbours of every vertex along edges that belong to one face only."""
    edges = Counter(edge for polygon in mesh.polygons for edge in polygon.edge_keys)
    links: dict[int, list[int]] = {}
    for (a, b), count in edges.items():
        if count == 1:
            links.setdefault(a, []).append(b)
            links.setdefault(b, []).append(a)
    return links


def _take_chain(links: dict[int, list[int]]) -> list[int]:
    """Follow one line of open edges to its end, removing it from *links*."""
    chain = [next(iter(links))]
    while links.get(chain[-1]):
        here = chain[-1]
        after = links[here].pop()
        links[after].remove(here)
        chain.append(after)
    for vertex in chain:
        if not links.get(vertex, [1]):
            links.pop(vertex)
    return chain


def ink_borders(obj, colour: str, width: float, rows: tuple[float, float]) -> list:
    """Ink lines along the open edges of *obj* (hems, cuffs) between two canvas heights."""
    links = _open_edges(obj.data)
    out = []
    while links:
        path = [to_px(obj.matrix_world @ obj.data.vertices[i].co) for i in _take_chain(links)]
        height = sum(p[1] for p in path) / len(path)
        if len(path) > 3 and rows[0] < height < rows[1]:
            name = f"{INK}{obj.name}_{len(out)}"
            path = resample(path, max(12, len(path)))
            out.append(tube(name, path, [(width * 0.62, width * 0.62)] * len(path),
                            flat(name, colour), segments=8, cap=False))
    return out


def cloth(name: str, tones: tuple[str, str, str, str], *, split: float = 0.4,
          occlusion: float = 0.75, rim: str | None = None, gloss: str | None = None):
    """A three-tone cel material from ``(lit, shade, deep, line)``."""
    return toon(name, tones[0], tones[1], deep=tones[2], split=split, deep_split=0.12,
                rim=Rim(rim, 0.86, 0.22) if rim else None,
                spec=Gloss(gloss, 0.72, 0.28) if gloss else None, occlusion=occlusion)


class Tailor:
    """Shared state of the outfit: the body, its surfaces and the materials."""

    def __init__(self, base: Base, add):
        self.base, self.add = base, add
        self.ivory = cloth("ivory", IVORY, rim="#FFFFFF")
        self.teal = cloth("teal", TEAL, rim="#5E9AA0")
        self.charcoal = cloth("charcoal", CHARCOAL, rim="#7B6C82")
        self.plum = cloth("plum", PLUM, split=0.36, rim="#9A7E88")
        self.leather = cloth("leather", LEATHER, rim="#92716A", gloss="#8A6A60")
        self.rust = cloth("rust", RUST, rim="#FFB08A")
        torso = base.region("top", "torso", "neck") > 0.5
        self.bodice = base.surface("top", torso, "bodice")
        limbs = base.region("skin", "torso", "thigh_l", "thigh_r", "shin_l", "shin_r") > 0.5
        self.body = base.surface("skin", limbs, "limbs")

    def plate(self, layer: str, name: str, outline, material, line: str, *, lift: float = 5.0,
              over=None, thickness: float = 3.0, step: float = 7.0, width: float = 1.6,
              bulge=None):
        """A flat piece of cloth draped over the bodice (or *over*)."""
        surface = drape(over or self.bodice, lift, soft=6)

        def depth(x: float, y: float) -> float:
            return surface(x, y) + (bulge(x, y) if bulge else 0.0)

        obj = sheet(name, outline, depth, material, thickness=thickness, step=step)
        self.add(layer, obj)
        self.add(layer, ink_edge(name, outline, depth, line, width))
        return obj

    def trim(self, layer: str, name: str, points, *, lift: float, radius: float = 1.5,
             over=None, material=None, line: str | None = GOLD_LINE, soft: int = 0):
        """A cord (gold unless *material* says otherwise) lying on the surface."""
        surface = drape(over or self.bodice, lift, soft=soft)
        path = [(x, y, surface(x, y)) for x, y in points]
        obj = tube(name, path, [(radius, radius * 0.7)] * len(path), material or gold(),
                   segments=8)
        if line:
            add_outline(obj, line, 0.8)
        self.add(layer, obj)
        return obj


def _line(*points, n: int = 10) -> list[tuple[float, float]]:
    """A polyline through *points* with *n* samples per segment."""
    out = []
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        out += [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n)]
    return [*out, points[-1]]


def under_layer(t: Tailor) -> None:
    """The ribbed high-neck top, leggings and shorts."""
    base = t.base
    sides = [f"{part}_{side}" for part in ("upper_arm", "forearm", "hand") for side in "lr"]
    torso = base.region("top", *sides) < 0.55
    height = base.verts("top")[:, 1]
    top = part_object(base, "inner_top", "top", t.charcoal, mask=torso & (height < 700),
                      relax=2, offset=0.5, subdivide=2, rows=(290, 600),
                      shape=_tuck)
    add_outline(top, CHARCOAL[3], 1.6)
    t.add("body", top)
    for hem in ink_borders(top, CHARCOAL[3], 1.6, (270, 310)):
        t.add("body", hem)
    for k, dx in enumerate((-46, -31, -16, 16, 31, 46)):
        rib = [(CX + dx * (0.62 + 0.38 * smoothstep(300, 390, y)) * (1 - 0.18 * smoothstep(
            440, 540, y)), y) for y in range(318, 545, 9)]
        t.trim("body", f"rib_{k}", rib, lift=0.9, radius=0.75,
               material=toon("rib", CHARCOAL[2], CHARCOAL[2]), line=None)
    legs = base.region("skin", "thigh_l", "thigh_r", "shin_l", "shin_r", "torso", "foot_l",
                       "foot_r") > 0.5
    leg_y = base.verts("skin")[:, 1]
    leggings = part_object(base, "leggings", "skin", t.plum, mask=legs & (leg_y > 700),
                           relax=2, offset=1.5, subdivide=2, rows=(796, 1500))
    add_outline(leggings, PLUM[3], 1.7)
    t.add("body", leggings)
    neck = base.region("skin", "neck", "head") > 0.3
    skin = toon("neck_skin", "#FFEBDD", "#EDB7A2", split=0.3, occlusion=0.5)
    throat = part_object(base, "throat", "skin", skin, mask=neck & (leg_y > 225),
                         rows=(236, 306), shape=_slim)
    add_outline(throat, "#8A4A42", 1.5)
    t.add("body", throat)


def _tuck(points: np.ndarray, normals: np.ndarray) -> np.ndarray:
    """Stand the collar off the neck, and pull the flaring skirt in under the belt."""
    out = points + normals * (5.0 * (1.0 - smoothstep_array(312.0, 350.0, points[:, 1])))[:, None]
    flare = np.clip((out[:, 1] - 545.0) / 60.0, 0.0, 1.0)
    limit = 72.0 + 14.0 * flare
    excess = np.maximum(np.abs(out[:, 0] - CX) - limit, 0.0) * flare
    out[:, 0] -= np.sign(out[:, 0] - CX) * excess
    out[:, 2] *= 1.0 - 0.35 * flare
    return out


def _slim(points: np.ndarray, _normals: np.ndarray) -> np.ndarray:
    """Keep the neck's skin inside the collar where it widens toward the shoulders."""
    out = points.copy()
    inside = 1.0 - smoothstep_array(266.0, 292.0, out[:, 1]) * 0.45
    out[:, 0] = CX + np.clip(out[:, 0] - CX, -34.0, 34.0) * np.maximum(inside, 0.75)
    return out


def shorts(t: Tailor) -> None:
    """High-waisted shorts, a folded half-peplum and the belts."""
    base = t.base
    y = base.verts("skin")[:, 1]
    hips = base.region("skin", "torso", "thigh_l", "thigh_r") > 0.6

    def flare(points, normals):
        grow = smoothstep_array(640.0, 805.0, points[:, 1]) * 9.0
        flat_normals = normals * np.array([1.0, 0.0, 1.0])
        return points + flat_normals * grow[:, None]
    pants = part_object(base, "shorts", "skin", t.charcoal, mask=hips & (y > 500) & (y < 860),
                        relax=4, offset=9.0, subdivide=2, shape=flare, rows=(540, 806))
    add_outline(pants, CHARCOAL[3], 1.7)
    t.add("body", pants)
    for hem in ink_borders(pants, CHARCOAL[3], 1.7, (780, 820)):
        t.add("body", hem)
    t.hips = _tree_of(pants)
    for k, side in enumerate((-1, 1)):
        fold = [(CX + side * (20 + 16 * smoothstep(560, 780, yy)), yy)
                for yy in range(572, 790, 12)]
        t.trim("body", f"crease_{k}", fold, lift=0.8, radius=0.9, over=t.hips,
               material=toon("crease", CHARCOAL[2], CHARCOAL[2]), line=None)
    t.trim("body", "fly", _line((CX, 566), (CX, 742)), lift=0.8, radius=0.8, over=t.hips,
           material=toon("crease", CHARCOAL[2], CHARCOAL[2]), line=None)
    _peplum(t)
    _belts(t)


def smoothstep_array(low: float, high: float, x: np.ndarray) -> np.ndarray:
    """:func:`common.smoothstep` for arrays."""
    u = np.clip((x - low) / (high - low), 0.0, 1.0)
    return u * u * (3 - 2 * u)


def _tree_of(obj):
    """A ray-cast tree over a finished object, in canvas space."""
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    points = [Vector(to_px(obj.matrix_world @ v.co)) for v in mesh.vertices]
    polygons = [list(p.vertices) for p in mesh.polygons]
    evaluated.to_mesh_clear()
    return BVHTree.FromPolygons(points, polygons)


def _peplum(t: Tailor) -> None:
    """Three overlapping pleats on her right hip."""
    folds = (((436, 552), (470, 552), (452, 700), (404, 684)),
             ((424, 552), (450, 552), (420, 692), (374, 664)),
             ((418, 552), (434, 552), (388, 672), (352, 634)))
    for k, corners in enumerate(reversed(folds)):
        a, b, c, d = corners
        outline = _line(a, b) + _line(b, c)[1:] + _line(c, d)[1:] + _line(d, a)[1:-1]
        t.plate("body", f"pleat_{k}", outline, t.charcoal, CHARCOAL[3], lift=12 + 13 * k,
                over=t.hips, bulge=lambda x, y: 10 * smoothstep(560, 680, y))


def _belts(t: Tailor) -> None:
    base = t.base
    mask = base.region("skin", "torso", "thigh_l", "thigh_r") > 0.5
    path, radii = [], []
    cx, half, depth, thick = ring_profile(base, "skin", mask, 545)
    for y in (535, 540, 545, 550, 555):
        path.append((cx, y, depth))
        radii.append((half + 10 + (y - 545) * 0.2, thick + 10))
    belt = tube("belt", path, radii, t.leather, segments=48)
    add_outline(belt, LEATHER[3], 1.6)
    t.add("body", belt)
    waist = drape(_tree_of(belt), 2.0)
    for k, x in enumerate((476, 560)):
        _buckle(t, "body", f"belt_buckle_{k}", (x, 545, waist(x, 545) + 2), (11, 9))
    strap = bez((446, 556), (440, 600), (408, 622), (388, 628), 24)
    t.trim("body", "belt_strap", strap, lift=62, soft=6, radius=4.0, over=t.hips,
           material=t.leather, line=LEATHER[3])
    for k in (8, 15):
        x, y = strap[k]
        t.add("body", button(f"strap_stud_{k}", x, y, drape(t.hips, 67, soft=6)(x, y), 2.6))


def _buckle(t: Tailor, layer: str, name: str, centre: tuple[float, float, float],
            half: tuple[float, float]) -> None:
    """A rectangular brass frame, *half* its width and height, with its prong."""
    (x, y, depth), (half_w, half_h) = centre, half
    corners = [(x - half_w, y - half_h), (x + half_w, y - half_h), (x + half_w, y + half_h),
               (x - half_w, y + half_h), (x - half_w, y - half_h)]
    path = [(px_, py_, depth) for px_, py_ in _line(*corners, n=6)]
    frame = tube(name, path, [(1.9, 1.9)] * len(path), gold(), segments=8, cap=False)
    add_outline(frame, GOLD_LINE, 1.0)
    t.add(layer, frame)
    prong = tube(f"{name}_prong", [(x - half_w, y, depth + 1), (x + half_w, y, depth + 1)],
                 [(1.3, 1.3)] * 2, gold(), segments=8)
    add_outline(prong, GOLD_LINE, 0.8)
    t.add(layer, prong)


def orbit(t: Tailor, layer: str, name: str, centre: tuple[float, float, float],
          radius: float, tilt: float = -0.35) -> None:
    """The planet-and-ring clasp: a brass ring crossed by a slanted bar."""
    x, y, depth = centre
    ring = torus(name, (x, y, depth), radius, radius * 0.2, gold())
    add_outline(ring, GOLD_LINE, 1.1)
    t.add(layer, ring)
    reach = radius * 1.75
    bar = [(x + s * reach * math.cos(tilt), y + s * reach * math.sin(tilt), depth + 3)
           for s in (-1.0, -0.6, 0.0, 0.6, 1.0)]
    thin = radius * 0.17
    crossing = tube(f"{name}_bar", bar, [(0.6, 0.6), (thin, thin), (thin * 1.2, thin * 1.2),
                                         (thin, thin), (0.6, 0.6)], gold(), segments=8)
    add_outline(crossing, GOLD_LINE, 1.0)
    t.add(layer, crossing)


def drape_panel(t: Tailor) -> None:
    """The teal star-chart panel on her left hip, its ivory lining and tassel."""
    def swing(x, y):
        return 16 * smoothstep(560, 760, y)
    lining = _line((560, 556), (612, 556), (690, 800), (672, 912), (628, 800), (560, 556))[:-1]
    t.plate("body", "drape_lining", lining, t.ivory, IVORY[3], lift=8, over=t.hips,
            bulge=swing)
    panel = _line((548, 554), (606, 554), (650, 640), (706, 772), (640, 862), (606, 720),
                  (556, 640), (548, 554))[:-1]
    t.plate("body", "drape_panel", panel, t.teal, TEAL[3], lift=14, over=t.hips, bulge=swing)
    surface = drape(t.hips, 18.0, soft=6)

    def cord(name, points, radius=1.4):
        path = [(x, y, surface(x, y) + swing(x, y)) for x, y in points]
        obj = tube(name, path, [(radius, radius * 0.7)] * len(path), gold(), segments=8)
        add_outline(obj, GOLD_LINE, 0.7)
        t.add("body", obj)
    cord("drape_hem", _line((556, 636), (606, 716), (640, 854), (700, 772), (648, 646)), 1.9)
    cord("drape_axis", _line((590, 562), (632, 700), (650, 806)))
    cord("drape_orbit", [(626 + 24 * math.cos(a), 676 + 34 * math.sin(a))
                         for a in np.linspace(0, 2 * math.pi, 40)], 1.1)
    for k, (x, y) in enumerate(((607, 620), (640, 736))):
        gem = star(f"drape_star_{k}", (x, y, surface(x, y) + swing(x, y) + 3), 9, 3, 4, gold(),
                   points=4)
        add_outline(gem, GOLD_LINE, 0.9)
        t.add("body", gem)
    orbit(t, "body", "drape_clasp", (572, 582, surface(572, 582) + 12), 13)
    tail = _line((566, 596), (582, 596), (594, 722), (580, 738), (568, 724), (566, 596))[:-1]
    t.plate("body", "drape_tassel", tail, t.ivory, IVORY[3], lift=24, over=t.hips, bulge=swing)


def boots(t: Tailor) -> None:
    """Heeled boots: the base's shoes, a shaft, an ivory cuff and crossed straps."""
    base = t.base
    shoe = cloth("boot", CHARCOAL, rim="#8B7A8C", gloss="#7F6E84")
    shoes = part_object(base, "shoes", "shoes", shoe, subdivide=2, offset=0.5)
    add_outline(shoes, CHARCOAL[3], 1.7)
    t.add("body", shoes)
    sole_mask = base.verts("shoes")[:, 1] > 1478
    sole = part_object(base, "soles", "shoes", gold(), mask=sole_mask, subdivide=1, offset=1.6)
    add_outline(sole, GOLD_LINE, 1.2)
    t.add("body", sole)
    for side, sign in (("r", -1), ("l", 1)):
        mask = base.region("skin", f"shin_{side}", f"foot_{side}") > 0.5

        def ring(y, grow, mask=mask):
            cx, half, depth, thick = ring_profile(base, "skin", mask, y)
            return (cx, y, depth), (half + grow, thick + grow)
        shaft = [ring(y, 6.0 + 3.0 * smoothstep(1330, 1240, y)) for y in range(1222, 1392, 10)]
        leg = tube(f"boot_shaft_{side}", [s[0] for s in shaft], [s[1] for s in shaft], shoe,
                   segments=36, cap=False)
        add_outline(leg, CHARCOAL[3], 1.7)
        t.add("body", leg)
        cuff_rings = [ring(y, 17.0 - 7.0 * (y - 1196) / 72) for y in range(1196, 1269, 8)]
        cuff = tube(f"boot_cuff_{side}", [s[0] for s in cuff_rings],
                    [s[1] for s in cuff_rings], t.ivory, segments=40, cap=False)
        add_outline(cuff, IVORY[3], 1.7)
        t.add("body", cuff)
        tree = _tree_of(cuff)
        cx = cuff_rings[4][0][0]
        on_cuff = drape(tree, 1.5)
        slit = _line((cx + sign * 4, 1198), (cx + sign * 10, 1266))
        t.trim("body", f"cuff_slit_{side}", slit, lift=1.2, radius=0.8, over=tree,
               material=toon("cuff_slit", IVORY[3], IVORY[3]), line=None)
        t.add("body", button(f"cuff_stud_{side}", cx - sign * 6, 1232, on_cuff(cx, 1232), 4.2))
        shaft_tree = _tree_of(leg)
        for k, (y0, y1) in enumerate(((1296, 1326), (1334, 1304))):
            half = shaft[8][1][0] - 1.5
            strap = _line((cx - half, y0), (cx + half, y1))
            t.trim("body", f"boot_strap_{side}_{k}", strap, lift=0.5, radius=3.4,
                   over=shaft_tree, material=t.leather, line=LEATHER[3])
        ring_ = torus(f"boot_ring_{side}", (cx, 1315, drape(shaft_tree, 7)(cx, 1315)), 8, 1.9,
                      gold())
        add_outline(ring_, GOLD_LINE, 1.0)
        t.add("body", ring_)


JACKET_RIGHT = chain(   # her right front (viewer's left), collar to hem
    bez((474, 312), (452, 322), (432, 330), (404, 338), 10),
    bez((404, 338), (398, 380), (408, 430), (424, 480), 12),
    bez((424, 480), (428, 500), (428, 506), (424, 516), 6),
    [(470, 530), (500, 500), (538, 470)],
    bez((538, 470), (500, 448), (474, 400), (474, 312), 14))
JACKET_LEFT = chain(
    bez((550, 312), (572, 322), (592, 330), (620, 338), 10),
    bez((620, 338), (626, 380), (618, 430), (602, 480), 12),
    bez((602, 480), (600, 500), (604, 510), (610, 522), 6),
    [(584, 526), (578, 492), (544, 474)],
    bez((544, 474), (560, 440), (560, 400), (550, 312), 14))
LAPEL_RIGHT = [(478, 304), (438, 326), (446, 346), (424, 352), (446, 404), (500, 452),
               (534, 470), (498, 420), (482, 368)]
LAPEL_LEFT = [(546, 304), (586, 326), (578, 346), (600, 352), (582, 400), (560, 440),
              (546, 470), (556, 420), (550, 368)]


def jacket(t: Tailor) -> None:
    """The cropped jacket: ivory fronts, wide lapels, epaulettes and the orbit clasp."""
    front = _line((485, 289), (498, 293), (CX, 295), (526, 293), (539, 289), (541, 313),
                  (CX, 318), (483, 313), (485, 289), n=8)[:-1]
    t.plate("body", "collar_front", front, t.charcoal, CHARCOAL[3], lift=5, width=1.5)
    back = _line((470, 300), (554, 300), (560, 330), (464, 330), (470, 300))[:-1]
    t.plate("body_back", "collar_back", back, t.teal, TEAL[3], lift=-60)
    layer = "jacket"
    t.plate(layer, "jacket_right", JACKET_RIGHT, t.ivory, IVORY[3], lift=9, width=1.8)
    t.plate(layer, "jacket_left", JACKET_LEFT, t.ivory, IVORY[3], lift=8, width=1.8)
    for name, lapel in (("right", LAPEL_RIGHT), ("left", LAPEL_LEFT)):
        points = _line(*lapel, lapel[0], n=6)[:-1]
        t.plate(layer, f"lapel_{name}", points, t.ivory, IVORY[3], lift=18, width=1.7,
                thickness=4.0)
    surface = drape(t.bodice, 14.0)
    for k, sign in enumerate((-1, 1)):
        epaulette = [(CX + sign * x, y) for x, y in ((62, 324), (104, 336), (107, 348),
                                                     (64, 337))]
        points = _line(*epaulette, epaulette[0], n=6)[:-1]
        t.plate(layer, f"epaulette_{k}", points, t.teal if sign < 0 else t.ivory,
                TEAL[3] if sign < 0 else IVORY[3], lift=23)
        edge = _line(*epaulette, epaulette[0], n=6)
        t.trim(layer, f"epaulette_trim_{k}", edge, lift=27, radius=1.3)
        x = CX + sign * 94
        t.add(layer, button(f"epaulette_stud_{k}", x, 341, surface(x, 341) + 14, 3.2))
    orbit(t, layer, "jacket_clasp", (541, 476, surface(541, 476) + 9), 14, -0.25)
    t.plate(layer, "jacket_tab", _line((556, 470), (604, 476), (604, 488), (556, 484),
                                       (556, 470))[:-1], t.leather, LEATHER[3], lift=13)
    for k, (dx, dy) in enumerate(((0, 0), (9, 4), (18, 1))):
        pin = star(f"lapel_pin_{k}", (578 + dx, 372 + dy, surface(578 + dx, 372) + 6), 6, 2.4,
                   3, gold(), points=4)
        add_outline(pin, GOLD_LINE, 0.8)
        t.add(layer, pin)
    strap = _line((446, 408), (458, 408), (466, 470), (454, 472), (446, 408))[:-1]
    t.plate(layer, "jacket_strap", strap, t.teal, TEAL[3], lift=22)
    _buckle(t, layer, "jacket_buckle", (460, 470, surface(460, 470) + 13), (9, 7))


def pendant(t: Tailor) -> None:
    """The compass brooch at her collar and the bar hanging from it."""
    surface = drape(t.bodice, 3.0)
    t.trim("body", "collar_cord", _line((CX, 306), (CX, 330)), lift=2.0, radius=1.3)
    depth = surface(CX, 342) + 5
    ring = torus("pendant_ring", (CX, 342, depth), 10, 2.1, gold())
    add_outline(ring, GOLD_LINE, 1.0)
    t.add("body", ring)
    for k, (dx, dy) in enumerate(((1, 0), (0, 1))):
        bar = tube(f"pendant_cross_{k}", [(CX - 15 * dx, 342 - 15 * dy, depth + 1),
                                          (CX + 15 * dx, 342 + 15 * dy, depth + 1)],
                   [(1.4, 1.4)] * 2, gold(), segments=8)
        add_outline(bar, GOLD_LINE, 0.8)
        t.add("body", bar)
    t.trim("body", "pendant_bar", _line((CX, 356), (CX, 398)), lift=6.0, radius=2.4)


def sleeves(t: Tailor) -> None:
    """Bishop sleeves (teal on her right, ivory on her left), cuffs, and both hands."""
    base = t.base
    skin = toon("hand_skin", "#FFEBDD", "#EDB7A2", split=0.34, occlusion=0.35)
    for side, material, line in (("r", t.teal, TEAL[3]), ("l", t.ivory, IVORY[3])):
        arm = base.region("top", f"upper_arm_{side}", f"forearm_{side}", f"hand_{side}") > 0.12
        sleeve = part_object(base, f"sleeve_{side}", "top", material, mask=arm, relax=1,
                             offset=1.5, subdivide=2)
        add_outline(sleeve, line, 1.8)
        t.add(f"arm_{side}", sleeve)
        for hem in ink_borders(sleeve, line, 1.8, (600, 800)):
            t.add(f"arm_{side}", hem)
        _cuff(t, side, _tree_of(sleeve))
        hand = base.region("skin", f"hand_{side}", f"forearm_{side}") > 0.6
        low = base.verts("skin")[:, 1] > 640
        for layer, variant in ((f"hand_{side}", "verts"), (f"hand_open_{side}", "open_hand")):
            obj = part_object(base, layer, "skin", skin, mask=hand & low, variant=variant,
                              subdivide=2)
            add_outline(obj, "#8A4A42", 1.3)
            t.add(layer, obj)


def _cuff(t: Tailor, side: str, tree) -> None:
    """A leather strap with a buckle around the gathered wrist, and the sleeve's star."""
    elbow, wrist = np.array(t.base.joint(f"elbow_{side}")), np.array(t.base.joint(
        f"wrist_{side}"))
    along = (wrist - elbow)[:2] / np.linalg.norm((wrist - elbow)[:2])
    across = np.array([-along[1], along[0]])
    layer = f"arm_{side}"
    middle = wrist[:2] - along * 17
    ends = [middle + across * _reach(tree, middle, across * sign) * sign for sign in (-1, 1)]
    strap = _line(tuple(ends[0]), tuple(ends[1]), n=20)
    t.trim(layer, f"cuff_strap_{side}", strap, lift=1.0, radius=4.6, over=tree,
           material=t.leather, line=LEATHER[3])
    x, y = middle + across * (4 if side == "r" else -4)
    _buckle(t, layer, f"cuff_buckle_{side}", (x, y, drape(tree, 8)(x, y)), (7, 8))
    x, y = elbow[:2] + along * 40
    gem = star(f"sleeve_star_{side}", (x, y, drape(tree, 3)(x, y)), 11, 5, 4, gold(), points=4)
    add_outline(gem, GOLD_LINE, 1.0)
    t.add(layer, gem)
    if side == "l":
        zigzag = [tuple(elbow[:2] + along * a + across * b) for a, b in
                  ((-6, 4), (44, -14), (62, -30), (132, -22))]
        t.trim(layer, "sleeve_trim", _line(*zigzag), lift=2.0, radius=2.2, over=tree)


def _reach(tree, middle, direction) -> float:
    """How far the surface in *tree* reaches from *middle* along *direction*, in pixels."""
    from mathutils import Vector
    reach = 0
    for r in range(2, 80):
        x, y = middle + direction * r
        if tree.ray_cast(Vector((x, y, 1000.0)), Vector((0, 0, -1.0)))[0] is None:
            break
        reach = r
    return max(8.0, reach - 0.5)


def ribbon(t: Tailor) -> None:
    """The rust ribbon knotted round her left upper arm: a strap, a clasp and two tails."""
    shoulder = np.array(t.base.joint("shoulder_l"))
    elbow = np.array(t.base.joint("elbow_l"))
    along = (elbow - shoulder)[:2] / np.linalg.norm((elbow - shoulder)[:2])
    across = np.array([-along[1], along[0]])
    if across[0] < 0:
        across = -across
    knot = shoulder[:2] + along * 74 + across * 14
    depth = 60.0
    layer = "ribbon"
    for k, (a, b, c, d, width) in enumerate((
            ((0, 0), (34, 6), (52, 52), (78, 104), 11.0),
            ((0, 0), (22, 14), (36, 66), (42, 128), 10.0))):
        curve = bez(*[tuple(knot + np.array(p)) for p in (a, b, c, d)], 28)
        left, right = [], []
        for i, (x, y) in enumerate(curve):
            x0, y0 = curve[max(0, i - 1)]
            x1, y1 = curve[min(len(curve) - 1, i + 1)]
            length = math.hypot(x1 - x0, y1 - y0)
            nx, ny = -(y1 - y0) / length, (x1 - x0) / length
            w = width * (0.35 + 0.65 * min(1.0, i / 9))
            left.append((x + nx * w, y + ny * w))
            right.append((x - nx * w, y - ny * w))
        tip = curve[-1]
        notch = (tip[0] * 0.8 + curve[-6][0] * 0.2, tip[1] * 0.8 + curve[-6][1] * 0.2)
        outline = [*left, notch, *reversed(right)]

        def ripple(x, y, k=k):
            return depth + 9 * k + 5 * math.sin((x + y) / 24.0)
        t.add(layer, sheet(f"ribbon_tail_{k}", outline, ripple, t.rust, thickness=2.5, step=6.0))
        t.add(layer, ink_edge(f"ribbon_tail_{k}", outline, ripple, RUST[3], 1.7))
    band = tube("ribbon_band", [(*(knot - across * 5 - along * 20), depth + 4),
                                (*(knot - across * 5 + along * 26), depth + 4)],
                [(7.0, 3.0)] * 2, t.leather, segments=12)
    add_outline(band, LEATHER[3], 1.4)
    t.add(layer, band)
    for k, shift in enumerate((-7, 7)):
        x, y = knot + across * shift
        ring = torus(f"ribbon_ring_{k}", (x, y, depth + 12), 8.5, 2.1, gold())
        add_outline(ring, GOLD_LINE, 1.0)
        t.add(layer, ring)


def thigh_strap(t: Tailor) -> None:
    """A leather strap and a brass drop on her right thigh."""
    base = t.base
    mask = base.region("skin", "thigh_r") > 0.5
    path, radii = [], []
    cx, half, depth, thick = ring_profile(base, "skin", mask, 855)
    for y in (848, 853, 858, 863):
        path.append((cx, y, depth))
        radii.append((half + 2 - (y - 855) * 0.1, thick + 3))
    band = tube("thigh_strap", path, radii, t.leather, segments=40)
    add_outline(band, LEATHER[3], 1.6)
    t.add("body", band)
    on_band = drape(_tree_of(band), 2.0)
    x = path[1][0] - 8
    _buckle(t, "body", "thigh_buckle", (x, 855, on_band(x, 855) + 2), (7, 10))
    drop = star("thigh_drop", (x, 882, on_band(x, 856) + 2), 13, 5, 5, gold(), points=4)
    add_outline(drop, GOLD_LINE, 1.0)
    t.add("body", drop)


def leg_trim(t: Tailor) -> None:
    """The gold constellation running down her left legging."""
    points = _line((580, 960), (584, 1050), (578, 1130), (580, 1190))
    t.trim("body", "leg_line", points, lift=3.5, radius=1.5, over=t.body)
    branch = _line((578, 1130), (560, 1088), (556, 1040))
    t.trim("body", "leg_branch", branch, lift=3.5, radius=1.3, over=t.body)
    depth = drape(t.body, 5)(578, 1130)
    gem = star("leg_star", (578, 1130, depth), 11, 5, 4, gold(), points=4)
    add_outline(gem, GOLD_LINE, 1.0)
    t.add("body", gem)


def build(base: Base, add) -> None:
    """Every piece of the outfit."""
    t = Tailor(base, add)
    under_layer(t)
    shorts(t)
    drape_panel(t)
    boots(t)
    thigh_strap(t)
    leg_trim(t)
    pendant(t)
    jacket(t)
    sleeves(t)
    ribbon(t)

