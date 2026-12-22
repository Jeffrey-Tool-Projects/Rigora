"""The export dialog builds, plans and queues exports from what its boxes show."""
from __future__ import annotations

import pytest

from rigora.puppet.document import Motion, PuppetDocument
from rigora.puppet.export_dialog import ExportDialog
from rigora.puppet.offline_export import ExportQueue

from _qt_skip import pytestmark  # noqa: E402,F401


@pytest.mark.parametrize("duration", [0.6667, 3.1666666, 0.9999, 12.34567, 1.0])
def test_a_take_of_any_length_can_be_exported_whole(qapp, tmp_path, duration):
    added = []
    dialog = ExportDialog(None, PuppetDocument(motions=[Motion("take", duration)]),
                          ExportQueue(), lambda *job: added.append(job) or job)
    try:
        dialog.target.setText(str(tmp_path / "take"))
        assert dialog.refresh() == []
        assert dialog.add_job() is not None
        assert added[0][2].end == pytest.approx(duration, abs=1e-3)
        assert added[0][2].end <= duration
    finally:
        dialog.deleteLater()


def test_a_document_without_sources_explains_itself(qapp):
    dialog = ExportDialog(None, PuppetDocument(), ExportQueue(), lambda *job: None)
    try:
        assert dialog.add_job() is None
        assert dialog.summary.text()
    finally:
        dialog.deleteLater()
