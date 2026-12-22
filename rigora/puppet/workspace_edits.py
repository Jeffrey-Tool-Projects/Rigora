"""What every workspace command that changes the open document shares."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog

from rigora.i18n.language_wrapper import language_wrapper

_RIG_EDIT_FAILED = ("puppet_rig_edit_failed", "{label} failed: {error}")


def edit_label(label: str) -> str:
    """The translated name of an undo step, for messages about it."""
    key = "puppet_edit_step_" + label.lower().replace(" ", "_")
    return language_wrapper.language_word_dict.get(key, label)


def run_document_edit(workspace, label: str, edit, *,
                      failure: tuple[str, str] = _RIG_EDIT_FAILED) -> object:
    """Run ``edit(document)`` as one undo step and show the document again.

    A ``ValueError`` undoes the change, is announced with the ``failure`` text
    and returns None. The canvas reloads then as well: undoing it replaced the
    records the canvas, the docks and the motion player were holding.
    """
    session = workspace.session
    error, result = None, None
    try:
        with session.transaction(label):
            result = edit(session.document)
    except ValueError as exc:
        error = exc
    workspace._canvas.load_document(session.document)   # noqa: SLF001
    workspace._update_session_actions()                 # noqa: SLF001
    if error is not None:
        key, fallback = failure
        workspace._announce(                            # noqa: SLF001
            key, fallback, label=edit_label(label), error=str(error))
    return result


def confirm_dialog(dialog: QDialog) -> bool:
    """Run a dialog nothing is read from afterwards; ``True`` when confirmed."""
    try:
        return dialog.exec() == QDialog.DialogCode.Accepted
    finally:
        dialog.deleteLater()
