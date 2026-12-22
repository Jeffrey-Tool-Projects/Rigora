"""R2.1 / R2.2 acceptance in the real hidden editor, invoked by verify_gui.py.

Imports a layered PSD through the preview dialog, updates its art from a
re-exported PSD and relinks a missing texture, checking the native GL
framebuffer after each step and that Undo restores the exact pixels.
Dialogs are answered in code; no desktop input is generated.
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SIZE = (96, 80)


def _fixtures():
    spec = importlib.util.spec_from_file_location("rigora_psd_fixtures",
                                                  ROOT / "tests" / "psd_fixtures.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _art(box, rgb) -> np.ndarray:
    image = np.zeros((SIZE[1], SIZE[0], 4), dtype=np.uint8)
    x0, y0, x1, y1 = box
    image[y0:y1, x0:x1] = (*rgb, 255)
    return image


def _write_psd(fx, path: Path, arm_rgb, *, with_eye: bool) -> None:
    stack = [
        fx.FixtureLayer("body", _art((10, 10, 60, 75), (220, 170, 140))),
        fx.GroupEnd(),
        fx.FixtureLayer("arm", _art((60, 20, 90, 40), arm_rgb), mask=True),
    ]
    if with_eye:
        stack.append(fx.FixtureLayer("eye", _art((25, 20, 35, 28), (20, 20, 20))))
    stack += [fx.GroupHeader("limbs"),
              fx.FixtureLayer("hat", _art((15, 0, 55, 12), (40, 60, 200)))]
    fx.save_psd_stack(path, SIZE, stack)


def _pixels(canvas, size: int = 192, *, premultiplied: bool = False) -> np.ndarray:
    from PySide6.QtGui import QImage
    image = canvas.render_offscreen_puppet(size, size)
    if image is None or image.isNull():
        raise RuntimeError("Empty GL frame")
    target = (QImage.Format.Format_RGBA8888_Premultiplied if premultiplied
              else QImage.Format.Format_RGBA8888)
    rgba = image.convertToFormat(target)
    data = np.frombuffer(rgba.constBits(), dtype=np.uint8)
    return data.reshape(size, rgba.bytesPerLine())[:, :size * 4].reshape(size, size, 4).copy()


def _digest(pixels: np.ndarray) -> str:
    return hashlib.sha256(pixels.tobytes()).hexdigest()


def _require(value, message: str) -> None:
    if not value:
        raise RuntimeError(message)


def _discarding():
    """Answer the unsaved-changes question with "Discard"."""
    from PySide6.QtWidgets import QMessageBox
    return patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard)


def _check_preview_import(editor, psd: Path) -> dict:
    """Import a layered PSD through the preview dialog, which is accepted in code."""
    from PySide6.QtWidgets import QTableWidget
    from rigora.puppet import workspace_import
    seen: list = []

    def accept(_editor, dialog):
        table = dialog.findChild(QTableWidget, "import_layers")
        seen.append([table.item(r, 1).text() for r in range(table.rowCount())])
        dialog.deleteLater()
        return True

    canvas = editor.canvas()
    with _discarding(), \
            patch.object(workspace_import.QFileDialog, "getOpenFileName",
                         return_value=(str(psd), "")), \
            patch.object(type(editor), "_exec_preview_dialog", accept):
        editor._import_psd_via_dialog()   # noqa: SLF001
    _require(seen == [["hat", "arm", "body"]], f"Preview did not list the layers: {seen}")
    _require([d.id for d in canvas.document().drawables] == ["body", "arm", "hat"],
             "PSD import failed")
    codes = {d.code for d in editor.last_import_preview.differences}
    _require("layer_mask_ignored" in codes, "Mask loss was not reported")
    imported = _pixels(canvas)
    _require(np.count_nonzero(imported[..., 3]) > 1000, "Imported rig did not render")
    return {"layers_listed": seen[0], "differences": sorted(codes),
            "frame_sha256": _digest(imported)}


def _rig_the_arm(editor, path: Path) -> None:
    """Give one part bone weights, which a later art update must keep, and save."""
    session = editor.session
    with session.transaction("Rig the arm"):
        arm = session.document.drawable("arm")
        arm.bone_weights = {"shoulder": [1.0] * len(arm.vertices)}
    editor.canvas().load_document(session.document)
    _require(editor.save_puppet(path), "Rigged save failed")


def _check_art_update(editor, psd: Path) -> dict:
    """Update the art from a re-exported PSD; Undo and Redo restore the exact pixels."""
    from rigora.puppet import workspace_assets

    def accept(_editor, dialog):
        dialog.set_action("+eye", "add")
        dialog.deleteLater()
        return True

    canvas, session = editor.canvas(), editor.session
    before = _digest(_pixels(canvas))
    with patch.object(workspace_assets.QFileDialog, "getOpenFileName",
                      return_value=(str(psd), "")), \
            patch.object(type(editor), "_run_asset_dialog", accept):
        editor._update_art_via_dialog()   # noqa: SLF001
    updated = canvas.document()
    _require(updated.drawable("arm").bone_weights == {"shoulder": [1.0] * 4},
             "Art update lost bone weights")
    _require(updated.drawable("eye") is not None, "New layer was not added")
    after = _digest(_pixels(canvas))
    _require(after != before, "Art update did not change the frame")
    _require(session.dirty and session.can_undo, "Art update was not one undoable edit")
    editor.undo()
    _require(_digest(_pixels(canvas)) == before, "Undo did not restore the pixels")
    editor.redo()
    _require(_digest(_pixels(canvas)) == after, "Redo did not restore the update")
    return {"frame_before": before, "frame_after": after, "undo_exact": True,
            "weights_kept": True}


def _check_relink(editor, root: Path, expected_frame: str) -> dict:
    """Open a file whose texture is missing and find the image in another folder."""
    from rigora.puppet.asset_update import find_missing_textures
    from rigora.puppet.document_io import save_puppet
    canvas, document = editor.canvas(), editor.session.document
    texture = document.drawable("hat").texture
    kept = document.textures.pop(texture)
    path = root / "art-missing.puppet"
    save_puppet(document, path)
    document.textures[texture] = kept
    with _discarding():
        _require(editor.open_puppet(path), "Document with a missing texture did not open")
    _require("missing" in editor._status_label.text(),   # noqa: SLF001
             "Missing texture was not announced")
    folder = root / "relink"
    folder.mkdir(exist_ok=True)
    (folder / Path(texture).name).write_bytes(kept)

    def search(_editor, dialog):
        dialog.search(folder)
        dialog.deleteLater()
        return True

    with patch.object(type(editor), "_run_asset_dialog", search):
        editor._relink_textures_via_dialog()   # noqa: SLF001
    _require(find_missing_textures(canvas.document()) == [], "Relink left a texture missing")
    _require(_digest(_pixels(canvas)) == expected_frame, "Relinked texture renders differently")
    return {"texture": texture, "frame_matches_original": True}


def check_asset_workflow(window, root: Path) -> dict:
    from PySide6.QtWidgets import QFileDialog
    fx = _fixtures()
    editor = window.editor
    first, second, rigged = (root / name for name in ("art-v1.psd", "art-v2.psd",
                                                      "art-rigged.puppet"))
    _write_psd(fx, first, (180, 120, 90), with_eye=False)
    _write_psd(fx, second, (30, 160, 60), with_eye=True)
    report = {"psd_preview_import": _check_preview_import(editor, first)}
    _rig_the_arm(editor, rigged)
    report["art_update"] = _check_art_update(editor, second)
    report["relink"] = _check_relink(editor, root, report["art_update"]["frame_after"])
    with patch.object(QFileDialog, "getSaveFileName", return_value=("", "")), _discarding():
        editor.open_puppet(rigged)
    return report
