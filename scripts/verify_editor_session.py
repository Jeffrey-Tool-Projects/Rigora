"""Real hidden editor acceptance, invoked by verify_gui.py's native GL worker."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch


def _require(value, message: str) -> None:
    if not value:
        raise RuntimeError(message)


def _answering(answer: str):
    """Answer the unsaved-changes question with the named button."""
    from PySide6.QtWidgets import QMessageBox
    return patch.object(QMessageBox, "question",
                        return_value=getattr(QMessageBox.StandardButton, answer))


def _check_history(editor) -> None:
    session = editor.session
    editor.canvas().set_parameter_value("ParamAngleX", 15)
    _require(not session.dirty, "Live parameter or runtime caches dirtied document")
    editor._add_parameter()   # noqa: SLF001
    _require(session.dirty and session.can_undo, "Authoring was not recorded")
    editor.undo()
    _require(not session.dirty, "Undo did not return to saved version")
    editor.redo()
    _require(session.dirty, "Redo did not restore edit")
    editor.undo()


def _check_mesh_gesture(editor) -> None:
    """One drag of several moves is one history step."""
    canvas, session = editor.canvas(), editor.session
    canvas.set_mesh_edit_enabled(True)
    x, y = canvas.document().drawables[-1].vertices[0]
    _require(canvas.begin_mesh_edit_at(x, y), "No vertex available for mesh edit")
    target, index = canvas._mesh_edit_target   # noqa: SLF001
    before = canvas.document().drawable(target).vertices[index]
    canvas.update_mesh_edit_drag(x + 2, y + 1)
    canvas.update_mesh_edit_drag(x + 4, y + 3)
    canvas.end_mesh_edit_drag()
    _require(session.dirty, "Mesh drag was not recorded")
    editor.undo()
    _require(canvas.document().drawable(target).vertices[index] == before,
             "Mesh undo did not restore vertex")
    _require(not session.can_undo, "A single drag created multiple history entries")
    canvas.set_mesh_edit_enabled(False)


def _check_composite_edit(editor, root: Path):
    """Undo and redo an edit of every authored collection. Returns the edited document."""
    from rigora.puppet.document_session import authored_copy
    from rigora.puppet.recovery import RecoveryStore
    canvas = editor.canvas()
    original = authored_copy(canvas.document())
    with editor.session.transaction("All authored collections") as document:
        document.parameters[0].default = document.parameters[0].max
        document.deformers[0].form["angle"] = 5.0
        document.drawables[0].opacity = 0.6
        document.drawables[0].bone_weights = {document.deformers[0].id: [1.0] * len(
            document.drawables[0].vertices)}
        document.expressions.clear()
        document.pose_groups.clear()
        document.physics_rigs.clear()
        document.motions[0].duration += 1.0
    changed = authored_copy(document)
    editor.undo()
    _require(authored_copy(canvas.document()) == original, "Composite undo lost authored state")
    editor.redo()
    _require(authored_copy(canvas.document()) == changed, "Composite redo lost authored state")
    editor._autosave()   # noqa: SLF001
    observer = RecoveryStore(root / "recovery")
    try:
        _require(observer.candidates() == ([], []), "Live session recovery was offered")
        _require(any(editor._recovery.directory.glob("*.puppet")),   # noqa: SLF001
                 "No recovery copy was saved")
    finally:
        observer.close()
    return changed


def _check_nothing_is_lost(window, saved: Path, changed) -> None:
    """A failed save and every cancelled dialog keep the edits and the file."""
    from PySide6.QtWidgets import QFileDialog
    from rigora.puppet.document_session import authored_copy
    editor = window.editor
    session = editor.session
    before = saved.read_bytes()
    with patch("rigora.puppet.workspace_files.save_puppet",
               side_effect=PermissionError("read only")):
        _require(not editor.save_puppet(saved), "Read-only save incorrectly succeeded")
    _require(session.dirty and saved.read_bytes() == before, "Failed save changed save point")
    with _answering("Cancel"):
        _require(not editor.open_puppet(saved), "Cancelled open replaced document")
        _require(not window.close(), "Cancelled close destroyed editor")
    _require(authored_copy(editor.canvas().document()) == changed, "Cancel lost edits")
    with _answering("Save"), patch.object(QFileDialog, "getSaveFileName", return_value=("", "")):
        session.path = None
        _require(not editor.open_puppet(saved), "Cancelled Save As discarded edits")


def _check_roundtrip(editor, saved: Path) -> None:
    from rigora.puppet.document_io import load_puppet
    from rigora.puppet.document_session import authored_copy
    session = editor.session
    _require(editor.save_puppet(saved), "Edited document save failed")
    _require(editor.open_puppet(saved), "Edited document reopen failed")
    _require(authored_copy(load_puppet(saved)) == authored_copy(editor.canvas().document()),
             "Saved/reopened authored state differs")
    token = session.revision
    editor._add_parameter()   # noqa: SLF001
    _require(not session.accepts(token), "Stale revision was accepted")
    editor.undo()
    _require(not session.accepts(token), "Undo revived stale revision")
    with _answering("Discard"):
        editor._add_parameter()   # noqa: SLF001
        _require(editor.open_puppet(saved), "Explicit discard did not open document")
    _require(not session.dirty, "Reopened document marked dirty")


def _check_recovery(editor, saved: Path, root: Path) -> None:
    """Recover the copy another session left behind, without touching the original."""
    from PySide6.QtWidgets import QFileDialog, QInputDialog
    from rigora.puppet.document_session import DocumentSession, authored_copy
    from rigora.puppet.recovery import RecoveryStore
    session = editor.session
    orphan = DocumentSession()
    orphan.bind(authored_copy(session.document))
    orphan.document.parameters[0].default = orphan.document.parameters[0].min
    abandoned = RecoveryStore(root / "recovery")
    try:
        archive = abandoned.write(orphan)
    finally:
        abandoned.close()
    before = saved.read_bytes()
    with patch.object(QInputDialog, "getItem", side_effect=lambda *args: (args[3][0], True)):
        editor._recover_document()   # noqa: SLF001
    _require(session.dirty and session.path is None, "Recovery did not create an unsaved document")
    _require(authored_copy(session.document) == authored_copy(orphan.document),
             "Recovery choice loaded the wrong document")
    recovered = root / "recovered-save.puppet"
    with patch.object(QFileDialog, "getSaveFileName", return_value=(str(recovered), "")):
        _require(editor.save_current_document(), "Recovered document could not be saved")
    _require(saved.read_bytes() == before and archive.exists(),
             "Recovery changed the original file or destroyed its recovery source")


def check_editor_session(window, root: Path) -> dict:
    editor = window.editor
    saved = root / "editor-session.puppet"
    _require(editor.save_puppet(saved), "Initial editor save failed")
    _check_history(editor)
    _check_mesh_gesture(editor)
    changed = _check_composite_edit(editor, root)
    _check_nothing_is_lost(window, saved, changed)
    _check_roundtrip(editor, saved)
    _check_recovery(editor, saved, root)
    return {"history": True, "mesh_gesture": True, "composite": True,
            "save_failure": True, "cancel_open_close": True, "cancel_save_as": True,
            "roundtrip": True, "stale_revision": True, "recovery_choice": True}
