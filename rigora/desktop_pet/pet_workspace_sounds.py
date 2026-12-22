"""Desktop Pet tab — the Sounds group.

A switch, a volume and one WAV file for each moment the pet can make a sound.
The choices go through the pet window, which saves them and reloads its player,
so a change is heard at the next click.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from rigora.desktop_pet import settings as pet_settings
from rigora.desktop_pet.click_sfx import EVENT_CLICK, EVENT_DRAG, EVENT_DROP, EVENT_NOTIFY
from rigora.desktop_pet.pet_workspace_toggles import _set_quietly, _tr
from rigora.gui.file_filters import translated_filter

# (event, label key, English label) for each row of the Sounds group.
_SOUND_ROWS: tuple[tuple[str, str, str], ...] = (
    (EVENT_CLICK, "desktop_pet_sound_click", "Click"),
    (EVENT_DRAG, "desktop_pet_sound_drag", "Picked up"),
    (EVENT_DROP, "desktop_pet_sound_drop", "Put down"),
    (EVENT_NOTIFY, "desktop_pet_sound_notify", "Notification"),
)


class PetWorkspaceSoundsMixin:
    """The Sounds group of :class:`PetWorkspace`."""

    def _build_sounds_group(self) -> QGroupBox:
        group = QGroupBox(_tr("desktop_pet_group_sounds", "Sounds"))
        layout = QVBoxLayout(group)
        self._sounds_check = QCheckBox(_tr("desktop_pet_sounds_enabled", "Play sounds"))
        self._sounds_check.toggled.connect(self._on_sounds_toggled)
        layout.addWidget(self._sounds_check)

        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        self._sound_files: dict[str, QLabel] = {}
        self._sound_clear: dict[str, QPushButton] = {}
        for row, (event, key, fallback) in enumerate(_SOUND_ROWS):
            name = QLabel()
            name.setObjectName("workspaceDescription")
            choose = QPushButton(_tr("desktop_pet_sound_choose", "Choose…"))
            choose.clicked.connect(lambda _=False, e=event: self._choose_sound(e))
            clear = QPushButton(_tr("desktop_pet_sound_clear", "Clear"))
            clear.clicked.connect(lambda _=False, e=event: self._set_sound(e, ""))
            for column, widget in enumerate((QLabel(_tr(key, fallback)), name, choose, clear)):
                grid.addWidget(widget, row, column)
            self._sound_files[event], self._sound_clear[event] = name, clear
        layout.addLayout(grid)

        volume = QHBoxLayout()
        volume.addWidget(QLabel(_tr("desktop_pet_sound_volume", "Volume:")))
        self._sound_volume = QSlider(Qt.Orientation.Horizontal)
        self._sound_volume.setRange(0, 100)
        self._sound_volume.valueChanged.connect(self._on_sound_volume_changed)
        volume.addWidget(self._sound_volume, 1)
        self._sound_volume_label = QLabel()
        self._sound_volume_label.setMinimumWidth(40)
        volume.addWidget(self._sound_volume_label)
        layout.addLayout(volume)
        self._show_sounds()
        return group

    def _show_sounds(self) -> None:
        """Show the saved sounds without saving them again."""
        saved = pet_settings.load()
        _set_quietly(self._sounds_check, saved["click_sfx_enabled"])
        for event, label in self._sound_files.items():
            path = str(saved["click_sfx_paths"].get(event) or "")
            label.setText(Path(path).name if path
                          else _tr("desktop_pet_sound_none", "(silent)"))
            label.setToolTip(path)
            self._sound_clear[event].setEnabled(bool(path))
        percent = round(saved["click_sfx_volume"] * 100)
        self._sound_volume.blockSignals(True)
        self._sound_volume.setValue(percent)
        self._sound_volume.blockSignals(False)
        self._sound_volume_label.setText(f"{percent}%")

    def _on_sounds_toggled(self, checked: bool) -> None:
        self._ensure_pet_window().set_click_sfx_enabled(bool(checked))

    def _on_sound_volume_changed(self, percent: int) -> None:
        self._sound_volume_label.setText(f"{percent}%")
        self._ensure_pet_window().set_click_sfx_volume(percent / 100)

    def _choose_sound(self, event: str) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, _tr("desktop_pet_sound_title", "Choose a sound"), "",
            translated_filter("file_filter_wav", "WAV audio", ("wav",)))
        if path:
            self._set_sound(event, path)

    def _set_sound(self, event: str, path: str) -> None:
        self._ensure_pet_window().set_click_sound(event, path)
        self._show_sounds()
