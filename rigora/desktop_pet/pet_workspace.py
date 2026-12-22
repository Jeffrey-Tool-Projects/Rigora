"""Desktop Pet — control panel (Tab 5).

The tab itself never shows the puppet; it owns a :class:`PetWindow`
(top-level overlay) and exposes the toggles the user needs to
launch / configure / dismiss it. Single overlay per session — the
window is reused across rig swaps so the GL context and uploaded
textures survive across "open a different .puppet" actions.

The tab composes four sibling mixins ahead of ``QWidget``:
``pet_workspace_ui`` (widget construction), ``pet_workspace_files`` (rig and
pet-script loading), ``pet_workspace_toggles`` (window and driver toggles) and
``pet_workspace_hotkeys`` (the Global hotkeys group). This module keeps the
overlay lifecycle, the settings mirror and the session restore.
"""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from rigora.system.best_effort import best_effort
from rigora.gui.control_tooltips import enable_control_tooltips
from rigora.desktop_pet import settings as pet_settings
from rigora.desktop_pet.pet_window import PetWindow
from rigora.desktop_pet.pet_workspace_files import (
    DEFAULT_EXAMPLE_PUPPET,
    PetWorkspaceFilesMixin,
    _resolve_bundled_example,
)
from rigora.desktop_pet.pet_workspace_hotkeys import (
    PetWorkspaceHotkeysMixin,
    hotkey_conflict_notice,
    saved_hotkeys,
)
from rigora.desktop_pet.pet_workspace_sounds import PetWorkspaceSoundsMixin
from rigora.desktop_pet.pet_workspace_toggles import PetWorkspaceTogglesMixin, _set_quietly
from rigora.desktop_pet.pet_workspace_characters import PetWorkspaceCharactersMixin
from rigora.desktop_pet.pet_workspace_ui import PetWorkspaceUiMixin
from rigora.i18n.language_wrapper import language_wrapper

logger = logging.getLogger("rigora.desktop_pet.pet_workspace")

__all__ = [
    "DEFAULT_EXAMPLE_PUPPET",
    "PetWindow",
    "PetWorkspace",
    "_resolve_bundled_example",
    "hotkey_conflict_notice",
    "language_wrapper",
    "pet_settings",
    "saved_hotkeys",
]

# Pet settings mirrored by a Window-group checkbox (attribute names).
_WINDOW_CHECKS = {
    "click_through": "_click_through_check",
    "anchor_locked": "_anchor_check",
    "always_on_bottom": "_on_bottom_check",
    "hide_on_fullscreen": "_fullscreen_check",
    "speech_enabled": "_speech_check",
    "hotkeys_enabled": "_hotkey_check",
}
# Driver keys mirrored by a Live-drivers checkbox.
_DRIVER_CHECKS = {
    "auto_idle": "_idle_check",
    "idle_motion": "_idle_motion_check",
    "auto_blink": "_blink_check",
    "drag_track": "_drag_check",
    "mouse_gaze": "_gaze_check",
    "idle_minigame": "_minigame_check",
    "mic_lipsync": "_mic_check",
    "music_rhythm": "_music_check",
    "webcam_tracking": "_webcam_check",
}
# Drivers the pet restarts by itself when it is created; the microphone and the
# camera are started by ticking their checkbox.
_SELF_RESTORED_DRIVERS = ("auto_idle", "idle_motion", "auto_blink", "drag_track", "mouse_gaze",
                          "music_rhythm", "idle_minigame")


def _mirror_number(tab, key: str, value) -> None:
    """Show a saved opacity or snap distance without writing it back."""
    control = tab._opacity_slider if key == "opacity" else tab._snap_spin   # noqa: SLF001
    number = round(value * 100) if key == "opacity" else int(value)
    control.blockSignals(True)
    control.setValue(number)
    control.blockSignals(False)
    if key == "opacity":
        tab._opacity_label.setText(f"{number}%")   # noqa: SLF001


class PetWorkspace(
    PetWorkspaceCharactersMixin,
    PetWorkspaceUiMixin,
    PetWorkspaceFilesMixin,
    PetWorkspaceSoundsMixin,
    PetWorkspaceTogglesMixin,
    PetWorkspaceHotkeysMixin,
    QWidget,
):
    """The control-panel tab. Owns one :class:`PetWindow`."""

    pet_created = Signal(object)
    """The :class:`PetWindow`, once, right after this tab creates it; plugins
    hear it as ``on_pet_created``."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pet_window: PetWindow | None = None
        self._tray = None  # set by the main window after construction
        self._init_companions()
        self._build_ui()
        self._restore_persisted_session()
        self._companions.start_enabled()
        self._start_screen_watch()
        enable_control_tooltips(self)

    # ---- persisted session restore -----------------------------

    def _restore_persisted_session(self) -> None:
        """If the user's previous Imervue session had a rig and /
        or a pet script loaded, re-load them so the pet returns to
        that state. ``show_on_launch`` separately controls whether
        the overlay shows itself automatically."""
        settings = pet_settings.load()
        if settings.get("hotkeys_enabled"):
            self._ensure_pet_window()       # the hotkeys also work before a rig is loaded
        last_path = str(settings.get("last_rig_path", "") or "")
        # Reload the rig silently (show=False) so a persisted pet does not
        # force itself open on startup — the overlay appears only when the
        # user explicitly enabled ``show_on_launch``.
        if last_path and Path(last_path).is_file() and self.load_puppet(last_path, show=False):
            self._reapply_persisted_toggles(settings)
            if settings.get("show_on_launch"):
                self._show_check.setChecked(True)
        # PetWindow restores the script itself from settings on
        # construction; refresh the workspace's label so the UI
        # mirrors what's actually loaded.
        script_path = str(settings.get("script_path", "") or "")
        if hasattr(self, "_current_script_label"):
            self._current_script_label.setText(
                self._format_script_label(script_path),
            )

    def _reapply_persisted_toggles(self, settings: dict) -> None:
        """Re-tick the workspace's checkboxes so the visible UI
        state matches the persisted state. The pet window already
        read its own state from settings during __init__; this is
        about syncing the workspace's checkboxes."""
        drivers = settings.get("drivers", {}) or {}
        for key, attr in _DRIVER_CHECKS.items():
            if drivers.get(key):
                getattr(self, attr).setChecked(True)

    # ---- pet-window lifecycle ----------------------------------

    def shutdown(self) -> None:
        """Release the independent overlay and tray owned by this workspace."""
        if getattr(self, "_companions", None) is not None:
            with best_effort("shut down companion characters", logger):
                self._shutdown_companions()
        pet, self._pet_window = self._pet_window, None
        if pet is not None:
            with best_effort("shut down desktop pet", logger):
                pet.shutdown()
            with best_effort("close desktop pet", logger):
                pet.close()
                pet.deleteLater()
        tray = getattr(self, "_tray", None)
        if tray is not None:
            tray.hide()

    def closeEvent(self, event) -> None:
        self.shutdown()
        super().closeEvent(event)

    def _ensure_pet_window(self) -> PetWindow:
        """Create the overlay on first need. Lazy so a user who
        never enables the tab never instantiates the GL widget."""
        if self._pet_window is None:
            self._pet_window = PetWindow()
            self._pet_window.visibility_changed.connect(
                self._on_pet_visibility_changed,
            )
            self._pet_window.setting_changed.connect(self._on_pet_setting_changed)
            # The pet restarted its zero-dependency drivers while it was being
            # built, before this connection existed.
            drivers = pet_settings.load().get("drivers", {}) or {}
            self._on_pet_setting_changed("drivers", {
                key: bool(drivers.get(key)) for key in _SELF_RESTORED_DRIVERS
            })
            self._on_pet_setting_changed("hotkeys_enabled", self._pet_window.hotkeys_enabled())
            self.pet_created.emit(self._pet_window)
        return self._pet_window

    def _on_pet_setting_changed(self, key: str, value) -> None:
        """Mirror a saved pet setting into its checkbox or the size combo (and
        the tray's click-through), so a change from the context menu, the tray
        or a hotkey no longer leaves the tab showing the old state."""
        if key == "drivers" and isinstance(value, dict):
            for name, attr in _DRIVER_CHECKS.items():
                if name in value:
                    _set_quietly(getattr(self, attr), value[name])
            return
        if key == "size_preset":
            index = self._size_combo.findData(str(value))
            if index >= 0:
                self._size_combo.blockSignals(True)
                self._size_combo.setCurrentIndex(index)
                self._size_combo.blockSignals(False)
            return
        if key in ("opacity", "snap_threshold"):
            _mirror_number(self, key, value)
            return
        if key.startswith("click_sfx"):
            self._show_sounds()
            return
        attr = _WINDOW_CHECKS.get(key)
        if attr is None:
            return
        _set_quietly(getattr(self, attr), value)
        if key == "click_through" and self._tray is not None:
            self._tray.sync_click_through(bool(value))

    def pet_window(self) -> PetWindow | None:
        """Test hook — returns the overlay if it's been created."""
        return self._pet_window

    def attach_tray(self, tray) -> None:
        """Workspace doesn't own the tray (the main window does),
        but it does need a back-reference so dock toggles can mirror
        into the tray menu's state. Optional — main window calls it
        after construction; tests skip it."""
        self._tray = tray
        if tray is not None:
            # The saved session was restored before the tray existed.
            tray.sync_visibility(self._pet_window is not None and self._pet_window.isVisible())
            tray.sync_click_through(pet_settings.load()["click_through"])
