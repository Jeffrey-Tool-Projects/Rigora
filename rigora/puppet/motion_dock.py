"""Bottom-docked motion playback panel.

Lists the motions in the active document, lets the user pick one,
and drives a :class:`MotionPlayer` via Play / Pause / Stop / Loop
controls. A scrub slider shows current playhead position and lets
the user seek.

Read-only for Phase 6 — motion editing UI (timeline keyframe drag /
segment-type swap) follows in a later phase.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from rigora.i18n.language_wrapper import language_wrapper
from rigora.puppet.motion_player import MotionPlayer
from rigora.system.ui_scale import scaled_px
from rigora.puppet.takes import take_label

if TYPE_CHECKING:
    from rigora.puppet.canvas import PuppetCanvas


_SCRUB_STEPS: int = 1000
_PLAYHEAD_INTERVAL_MS: int = 50


class MotionDock(QDockWidget):
    """Lists motions on the current document and drives a MotionPlayer."""

    motion_picked = Signal(str)
    motion_edited = Signal()
    """The user changed the bound motion itself (its loop flag)."""

    def __init__(self, canvas: PuppetCanvas, parent=None):
        lang = language_wrapper.language_word_dict
        super().__init__(lang.get("puppet_motions_dock", "Motions"), parent)
        self._canvas = canvas
        self._player = MotionPlayer(canvas, self)
        self._document = canvas.document()
        self._playhead_timer = QTimer(self)
        self._playhead_timer.setInterval(_PLAYHEAD_INTERVAL_MS)
        self._playhead_timer.timeout.connect(self._show_playhead)
        self._inner = QWidget()
        layout = QVBoxLayout(self._inner)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self._list = QListWidget()
        self._list.setMinimumHeight(scaled_px(48))
        # Single-click binds the motion to the player and starts playback
        # right away — the most-asked-for UX in animation tools, matches
        # the brush-preset lists of raster paint apps / the preset previews of photo managers /
        # most DAWs. Double-click is harmless because binding +
        # play is idempotent on the live motion.
        self._list.itemClicked.connect(self._on_item_clicked)
        self._list.itemDoubleClicked.connect(self._on_item_double_clicked)
        layout.addWidget(self._list, stretch=1)

        controls = self._build_controls()
        layout.addWidget(controls)

        self._scrub = QSlider(Qt.Orientation.Horizontal)
        self._scrub.setToolTip(lang.get(
            "puppet_scrub_tip", "Drag to move to another position in the current motion."))
        self._scrub.setRange(0, _SCRUB_STEPS)
        self._scrub.sliderMoved.connect(self._on_scrub_moved)
        layout.addWidget(self._scrub)

        self._time_label = QLabel("0.00 / 0.00 s")
        self._time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._time_label)

        self.setWidget(self._inner)

        canvas.document_loaded.connect(self._rebuild_motions)
        self._player.state_changed.connect(self._refresh_transport)
        self._rebuild_motions()
        self._refresh_transport()

    # ---- public -------------------------------------------------------

    def player(self) -> MotionPlayer:
        return self._player

    def select_motion(self, name: str) -> bool:
        for i in range(self._list.count()):
            item = self._list.item(i)
            if item.text() == name:
                self._list.setCurrentRow(i)
                self._activate_motion(name)
                return True
        return False

    # ---- rebuild ------------------------------------------------------

    def _rebuild_motions(self) -> None:
        self._list.clear()
        document = self._canvas.document()
        self._follow_document(document)
        if document is None or not document.motions:
            placeholder = QListWidgetItem(
                language_wrapper.language_word_dict.get(
                    "puppet_motions_empty", "(No motions)",
                ),
            )
            placeholder.setFlags(placeholder.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self._list.addItem(placeholder)
            return
        for motion in document.motions:
            item = QListWidgetItem(motion.name)
            label = take_label(motion)
            if label:
                # Recorded takes say where they came from and when (R3.3).
                inputs = ", ".join((motion.take or {}).get("inputs") or [])
                item.setToolTip(f"{label}\n{inputs}" if inputs else label)
            self._list.addItem(item)

    def _follow_document(self, document) -> None:
        """Keep the player on the motion the document now holds. Undo swaps
        every motion for a copy; another document has none of the old ones."""
        same, self._document = document is self._document, document
        current = self._player.motion()
        motions = document.motions if document is not None else []
        if current is None or any(motion is current for motion in motions):
            return
        match = next((m for m in motions if m.name == current.name), None) if same else None
        if match is not None:
            self._player.rebind(match)
        else:
            self._player.set_motion(None)

    def _build_controls(self) -> QWidget:
        lang = language_wrapper.language_word_dict
        wrapper = QWidget()
        row = QHBoxLayout(wrapper)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        self._play_btn = QPushButton(lang.get("puppet_play", "Play"))
        self._play_btn.clicked.connect(self._on_play)
        row.addWidget(self._play_btn)

        self._pause_btn = QPushButton(lang.get("puppet_pause", "Pause"))
        self._pause_btn.clicked.connect(self._player.pause)
        row.addWidget(self._pause_btn)

        self._stop_btn = QPushButton(lang.get("puppet_stop", "Stop"))
        self._stop_btn.clicked.connect(self._player.stop)
        row.addWidget(self._stop_btn)

        self._loop_box = QCheckBox(lang.get("puppet_loop", "Loop"))
        self._loop_box.setChecked(self._player.loop())
        self._loop_box.toggled.connect(self._on_loop_toggled)
        row.addWidget(self._loop_box)

        return wrapper

    # ---- slots --------------------------------------------------------

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        """Single-click handler — bind the picked motion and start
        playing so users see the motion immediately. The dock's Stop
        button is the way to silence playback."""
        if not (item.flags() & Qt.ItemFlag.ItemIsEnabled):
            return
        self._activate_motion(item.text())
        self._player.play()

    _on_item_double_clicked = _on_item_clicked      # the old gesture still works

    def _on_loop_toggled(self, loop: bool) -> None:
        self._player.set_loop(loop)
        self.motion_edited.emit()

    def _activate_motion(self, name: str) -> None:
        document = self._canvas.document()
        if document is None:
            return
        match = next((m for m in document.motions if m.name == name), None)
        if match is None:
            return
        self._player.set_motion(match)
        self.motion_picked.emit(name)

    def _on_play(self) -> None:
        if self._player.motion() is None and self._list.currentItem() is not None:
            item = self._list.currentItem()
            if item.flags() & Qt.ItemFlag.ItemIsEnabled:
                self._activate_motion(item.text())
        self._player.play()

    def _on_scrub_moved(self, step: int) -> None:
        duration = self._player.duration()
        if duration <= 0:
            return
        self._player.seek(duration * step / _SCRUB_STEPS)

    def _refresh_transport(self) -> None:
        if self._loop_box.isChecked() != self._player.loop():
            self._loop_box.blockSignals(True)   # showing the motion's flag, not setting it
            self._loop_box.setChecked(self._player.loop())
            self._loop_box.blockSignals(False)
        playing = self._player.is_playing()
        self._play_btn.setEnabled(not playing)
        self._pause_btn.setEnabled(playing)
        if not playing:
            self._playhead_timer.stop()
        elif not self._playhead_timer.isActive():
            self._playhead_timer.start()    # the player reports steps, not every frame
        self._show_playhead()

    def _show_playhead(self) -> None:
        elapsed, duration = self._player.elapsed(), self._player.duration()
        if self._player.loop() and elapsed > duration > 0:
            elapsed %= duration
        self._time_label.setText(f"{elapsed:.2f} / {duration:.2f} s")
        if duration > 0 and not self._scrub.isSliderDown():
            self._scrub.blockSignals(True)
            self._scrub.setValue(int(elapsed / duration * _SCRUB_STEPS))
            self._scrub.blockSignals(False)
