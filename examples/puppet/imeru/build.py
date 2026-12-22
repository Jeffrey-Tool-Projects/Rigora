"""Build the bundled Imeru from the separated parts of her 3D model.

Run ``py -3 examples/puppet/imeru/build.py`` from anywhere. The default build reads the
stored pictures in ``artwork/parts``, writes the meshes and movements, and validates the
packed archive; it does not start Blender. ``--render`` models and renders the parts again
first. The earlier versions stay available for study: ``build_illustrated`` packs the four
painted plates and ``build_native`` the first Blender model.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for _path in (HERE, ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import art  # noqa: E402
import cutout  # noqa: E402
import illustrated  # noqa: E402
import layered_rig  # noqa: E402
import motions  # noqa: E402
import render3d  # noqa: E402
import rig  # noqa: E402
from rigora.puppet.document import PuppetDocument  # noqa: E402
from rigora.puppet.document_io import save_puppet  # noqa: E402
from rigora.puppet.format_schema import check_puppet_file  # noqa: E402

OUTPUT = HERE.parent / "imeru.puppet"
#: Empty canvas above the ahoge, trimmed so a desktop pet window is no taller than she is.
TOP_MARGIN = 200
DISPLAY_NAMES = {
    "ParamHairFront": "Hair front sway",
    "ParamHairSide": "Side locks sway",
    "ParamHairBack": "Back hair sway",
    "ParamArmRA": "Right arm raise",
    "ParamArmRB": "Right forearm bend",
    "ParamArmLA": "Left arm raise",
    "ParamArmLB": "Left forearm bend",
}


def trim_top(doc: PuppetDocument, top: int) -> None:
    """Drop *top* pixels of empty canvas: every vertex and anchor moves up by that much."""
    for drawable in doc.drawables:
        drawable.vertices = [(x, y - top) for x, y in drawable.vertices]
    for deformer in doc.deformers:
        ax, ay = deformer.form["anchor"]
        deformer.form["anchor"] = [ax, ay - top]
    doc.size = (doc.size[0], doc.size[1] - top)


def _save(doc: PuppetDocument, output: Path) -> dict:
    """Add the shared motions, expressions and names, write *output* and check it."""
    doc.motions = motions.motions()
    doc.expressions = motions.expressions()
    doc.display_names = dict(DISPLAY_NAMES)
    save_puppet(doc, output)
    return check_puppet_file(output)


def build(output: Path = OUTPUT, *, render: bool = False) -> dict:
    """Pack Imeru from her separated parts; return the format check of the written file.

    With *render* True the parts are first modelled, rendered and cut out again.
    """
    if render:
        cutout.render()
        cutout.cut()
    return _save(layered_rig.build(), output)


def build_illustrated(output: Path) -> dict:
    """Pack the earlier version drawn on four illustration plates."""
    return _save(illustrated.build(), output)


def build_native(output: Path, *, render: bool = True) -> dict:
    """Render, rig and save the first Blender model of Imeru.

    With *render* False the layers come from the last render in ``render3d.CACHE``.
    """
    if render:
        render3d.render(render3d.CACHE)
    doc = rig.build(art.all_layers())
    trim_top(doc, TOP_MARGIN)
    return _save(doc, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--render", action="store_true",
                        help="model and render the parts again in Blender before packing them")
    report = build(render=parser.parse_args().render)
    print(f"{OUTPUT}: valid={report['valid']}, issues={len(report['issues'])}")
    sys.exit(0 if report["valid"] and not report["issues"] else 1)
