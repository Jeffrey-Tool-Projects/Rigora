"""Turn the Blender renders of ``blender/figure.py`` into the 2D parts Imeru is rigged from.

``render()`` runs Blender and leaves full-canvas pictures at twice the canvas size plus
``maps.npz`` (the model's depth and facial shape keys, sampled over the canvas) in the
ignored ``render/parts/`` folder. ``cut()`` crops every picture, splits the sleeves at the elbow,
paints the few flat overlays, and writes ``artwork/parts/``: one PNG per part and
``parts.npz``, which is all that ``build.py`` needs.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from render3d import HERE, LAYER_NAME, find_blender

ENTRY = HERE / "blender" / "figure.py"
RENDERS = HERE / "render" / "parts"
PARTS = HERE / "artwork" / "parts"
#: Render pixels and stored texture pixels per canvas pixel.
RENDER_SCALE, TEXTURE_SCALE = 2, 1.5
#: Transparent pixels kept around a part, so filtering never touches the texture's edge.
PADDING = 4
#: Width of the line around the elbow, in render pixels.
INK_WIDTH = 4.0
SHADOW_COLOUR = (196, 120, 104)
NAPE_COLOUR, NAPE_ROWS = (12, 30, 42), (200, 400)
BLUSH_COLOUR = (255, 122, 122)
#: Where the cheeks are, on the canvas: (x offset from the middle, y), radii.
CHEEK, CHEEK_RADII = (43.0, 219.0), (15.0, 6.5)
_REPORT = re.compile(r"^(rendered |maps: |built )")


def render(out: Path = RENDERS) -> None:
    """Model Imeru in a headless Blender and render every part into *out*."""
    target = Path(out).resolve()
    if not target.is_relative_to(HERE):
        raise ValueError(f"render output must stay inside {HERE}: {target}")
    command = [find_blender(), "-b", "--factory-startup", "--python-exit-code", "1",
               "--python", str(ENTRY), "--", str(target)]
    # Blender runs this example's own script with a path checked above, never a shell.
    result = subprocess.run(command, capture_output=True, text=True,  # NOSONAR
                            encoding="utf-8", errors="replace", check=False)
    for line in result.stdout.splitlines():
        if _REPORT.match(line):
            print(line)
    if result.returncode != 0:
        sys.stderr.write(result.stdout[-3000:] + result.stderr[-3000:])
        raise RuntimeError("Blender render failed")


def premultiplied_resize(rgba: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """Resize without dark fringes, and carry the edge colour on under transparent pixels."""
    pixels = rgba.astype(np.float32)
    alpha = pixels[..., 3:4] / 255.0
    planes = [pixels[..., k:k + 1] * alpha for k in range(3)] + [pixels[..., 3:4]]
    out = np.stack([np.asarray(Image.fromarray(p[..., 0]).resize(size, Image.Resampling.BOX))
                    for p in planes], axis=-1)
    share = out[..., 3:4] / 255.0
    colour = np.where(share > 1e-3, out[..., :3] / np.maximum(share, 1e-3), 0.0)
    known = share[..., 0] > 1e-3
    for _ in range(3):
        grown, weight = _spread(colour * known[..., None]), _spread(known[..., None] * 1.0)
        fill = ~known & (weight[..., 0] > 0)
        colour[fill] = (grown / np.maximum(weight, 1e-6))[fill]
        known |= fill
    return np.clip(np.concatenate([colour, out[..., 3:4]], -1) + 0.5, 0, 255).astype(np.uint8)


def _spread(values: np.ndarray) -> np.ndarray:
    padded = np.pad(values, ((1, 1), (1, 1), (0, 0)))
    return padded[1:-1, :-2] + padded[1:-1, 2:] + padded[:-2, 1:-1] + padded[2:, 1:-1]


def split_elbow(sleeve: np.ndarray, elbow: np.ndarray, wrist: np.ndarray,
                ink: tuple[int, int, int]) -> tuple[np.ndarray, np.ndarray]:
    """Cut a sleeve into an upper arm and a forearm that share a round elbow.

    Both pieces keep the disc around the joint, so the arm bends like a jointed paper doll
    with no gap. The upper arm's round end is inked. The forearm covers that line until the
    elbow bends; its own round end is one line width smaller, so the line then shows.
    """
    height, width = sleeve.shape[:2]
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float32)
    along = (wrist - elbow)[:2] / np.linalg.norm((wrist - elbow)[:2])
    across = np.array([-along[1], along[0]])
    u = (xs - elbow[0]) * along[0] + (ys - elbow[1]) * along[1]
    v = (xs - elbow[0]) * across[0] + (ys - elbow[1]) * across[1]
    row = (np.abs(u) < 1.5) & (sleeve[..., 3] > 128)
    centre = (v[row].min() + v[row].max()) / 2
    radius = (v[row].max() - v[row].min()) / 2
    distance = np.hypot(u, v - centre)
    disc = np.clip(radius - distance + 0.5, 0.0, 1.0)
    upper, lower = sleeve.copy(), sleeve.copy()
    upper[..., 3] = (sleeve[..., 3] * np.maximum(disc, u < 0)).astype(np.uint8)
    inner = np.clip(radius - INK_WIDTH - distance + 0.5, 0.0, 1.0)
    lower[..., 3] = (sleeve[..., 3] * np.maximum(inner, u > 0)).astype(np.uint8)
    line = (distance > radius - INK_WIDTH) & (u > 0) & (upper[..., 3] > 0)
    upper[line, :3] = ink
    joint = elbow[:2] + across * centre
    return upper, lower, joint


def fringe_shadow(face: np.ndarray, fringe: np.ndarray, scale: int) -> np.ndarray:
    """The shadow the fringe throws on the forehead and eyes, as a flat overlay."""
    solid = Image.fromarray(face[..., 3]).filter(ImageFilter.MaxFilter(3))
    skin = np.asarray(solid) > 0
    ys, xs = np.nonzero(skin)
    filled = np.zeros_like(skin)
    for y in np.unique(ys):         # the eye openings count as face
        row = xs[ys == y]
        filled[y, row.min():row.max() + 1] = True
    inner = np.asarray(Image.fromarray((filled * 255).astype(np.uint8)).filter(
        ImageFilter.MinFilter(4 * scale + 1))) / 255.0
    dropped = np.roll(fringe[..., 3], (9 * scale, 3 * scale), axis=(0, 1)) / 255.0
    rows = np.arange(face.shape[0])[:, None] / scale
    fade = np.clip((232.0 - rows) / 24.0, 0.0, 1.0)
    out = np.zeros_like(face)
    out[..., :3] = SHADOW_COLOUR
    out[..., 3] = (inner * dropped * fade * 92).astype(np.uint8)
    return out


def blush(shape: tuple[int, ...], side: int, scale: int) -> np.ndarray:
    """One soft cheek with three short pen strokes across it."""
    ys, xs = np.mgrid[0:shape[0], 0:shape[1]].astype(np.float32) / scale
    x = xs - (512.0 + side * CHEEK[0])
    y = ys - CHEEK[1]
    soft = np.clip(1.0 - np.hypot(x / CHEEK_RADII[0], y / CHEEK_RADII[1]), 0.0, 1.0) ** 0.8
    strokes = np.zeros_like(soft)
    for k in (-1, 0, 1):
        slant = np.abs(x - k * 6.0 + y * 0.6)
        strokes = np.maximum(strokes, np.clip(0.9 - slant, 0, 1) * (np.abs(y) < 3.2))
    out = np.zeros(shape, np.uint8)
    out[..., :3] = BLUSH_COLOUR
    out[..., 3] = np.clip(soft * 150 + strokes * 110, 0, 255).astype(np.uint8)
    return out


def fill_nape(hair: np.ndarray, scale: int) -> np.ndarray:
    """Close the gap between the two back locks, where only the neck and torso hide it."""
    out = hair.copy()
    for y in range(NAPE_ROWS[0] * scale, NAPE_ROWS[1] * scale):
        solid = np.nonzero(hair[y, :, 3] > 200)[0]
        out[y, solid.min():solid.max() + 1, 3] = 255
        gap = np.zeros(hair.shape[1], bool)
        gap[solid.min():solid.max() + 1] = True
        gap[solid] = False
        out[y, gap, :3] = NAPE_COLOUR
    return out


def _load(renders: Path) -> dict[str, np.ndarray]:
    out = {}
    for path in sorted(renders.glob("*.png")):
        if LAYER_NAME.fullmatch(path.stem) and path.stem != "preview":
            with Image.open(path) as image:
                out[path.stem] = np.asarray(image.convert("RGBA"))
    return out


def cut(renders: Path = RENDERS, target: Path = PARTS) -> dict[str, tuple[int, int]]:
    """Write every part of the pictures in *renders* to *target*; return the parts' sizes."""
    layers = _load(renders)
    with np.load(renders / "maps.npz", allow_pickle=False) as data:
        maps = {name: data[name] for name in data.files}
    for side, ink in (("r", (11, 23, 32)), ("l", (75, 62, 60))):
        elbow, wrist = (maps[f"joint/{name}_{side}"].astype(float) * RENDER_SCALE
                        for name in ("elbow", "wrist"))
        upper, lower, joint = split_elbow(layers.pop(f"arm_{side}"), elbow, wrist, ink)
        layers[f"upper_arm_{side}"], layers[f"forearm_{side}"] = upper, lower
        maps[f"joint/elbow_{side}"][:2] = joint / RENDER_SCALE
    layers["hair_back"] = fill_nape(layers["hair_back"], RENDER_SCALE)
    layers["fringe_shadow"] = fringe_shadow(layers["face"], layers["bangs"], RENDER_SCALE)
    for side, sign in (("r", -1), ("l", 1)):
        layers[f"cheek_{side}"] = blush(layers["face"].shape, sign, RENDER_SCALE)
    target.mkdir(parents=True, exist_ok=True)
    sizes = {}
    for name, rgba in layers.items():
        ys, xs = np.nonzero(rgba[..., 3] > 2)
        step = RENDER_SCALE * 2     # keeps corners on whole canvas and texture pixels
        x0, y0 = ((v.min() // RENDER_SCALE - PADDING) // step * step for v in (xs, ys))
        x1, y1 = ((v.max() // RENDER_SCALE + PADDING) // step * step + step for v in (xs, ys))
        crop = _crop(rgba, (x0, y0, x1, y1))
        size = (int((x1 - x0) * TEXTURE_SCALE), int((y1 - y0) * TEXTURE_SCALE))
        Image.fromarray(premultiplied_resize(crop, size), "RGBA").save(
            target / f"{name}.png", optimize=True)
        maps[f"{name}/bounds"] = np.array([x0, y0, x1, y1], np.float32)
        sizes[name] = size
    np.savez_compressed(target / "parts.npz", **maps)
    return sizes


def _crop(rgba: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    """The canvas *box* of a render, padded with nothing where it leaves the picture."""
    x0, y0, x1, y1 = (int(v) * RENDER_SCALE for v in box)
    out = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
    top, left = max(0, y0), max(0, x0)
    piece = rgba[top:y1, left:x1]
    out[top - y0:top - y0 + piece.shape[0], left - x0:left - x0 + piece.shape[1]] = piece
    return out


if __name__ == "__main__":
    if "--cut-only" not in sys.argv:
        render()
    written = cut()
    print(f"{len(written)} parts written to {PARTS}")
