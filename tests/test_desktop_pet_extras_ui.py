"""The Desktop Pet tab's Sounds page and local LLM dialogue settings.

Runs the built tab with a stand-in for the pet window (a ``QOpenGLWidget``) that
saves its settings the way the window does, so it runs without a GL context.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QFileDialog

from rigora.desktop_pet import pet_roster
from rigora.desktop_pet import pet_workspace as mod
from rigora.desktop_pet import settings as pet_settings
from rigora.desktop_pet.llm_dialogue import DEFAULT_BASE_URL, DEFAULT_MODEL
from rigora.desktop_pet.pet_drivers import LlmDialogueController
from rigora.desktop_pet.pet_workspace import PetWorkspace

MAIN = pet_settings.DEFAULT_PET_ID


class _Pet(QObject):
    """What the page needs from a pet window: saved settings, sounds and dialogue."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[tuple] = []
        self._llm = LlmDialogueController(self, lambda _line: None, lambda _reason: None)

    def persist(self, **fields) -> None:
        pet_settings.update(**fields)

    def setting(self, key, default):
        return pet_settings.load().get(key, default)

    def isVisible(self) -> bool:  # noqa: N802 - the Qt name
        return False

    def set_click_sfx_enabled(self, enabled) -> None:
        self.calls.append(("enabled", enabled))

    def set_click_sfx_volume(self, volume) -> None:
        self.calls.append(("volume", volume))

    def set_click_sound(self, event, path) -> None:
        self.calls.append((event, path))
        pet_settings.update(click_sfx_paths={event: path} if path else {})


@pytest.fixture
def tab(qapp, monkeypatch):
    monkeypatch.setattr(mod.language_wrapper, "language_word_dict", {})
    ws = PetWorkspace()
    yield ws
    ws._pet_window = None
    ws.deleteLater()


def _select(tab, pet_id):
    for row in range(tab._character_list.count()):
        item = tab._character_list.item(row)
        if item.data(0x0100) == pet_id:         # Qt.ItemDataRole.UserRole
            tab._character_list.setCurrentItem(item)
            return
    raise AssertionError(pet_id)


# ---- sounds ----------------------------------------------------------


def test_the_sounds_page_shows_what_is_saved(tab):
    pet_settings.update(click_sfx_enabled=True, click_sfx_volume=0.25,
                        click_sfx_paths={"click": "C:/Sounds/pop.wav"})
    tab._on_pet_setting_changed("click_sfx_enabled", True)
    assert tab._sounds_check.isChecked()
    assert tab._sound_files["click"].text() == "pop.wav"
    assert tab._sound_files["drag"].text() == "(silent)"
    assert tab._sound_clear["click"].isEnabled()
    assert not tab._sound_clear["drag"].isEnabled()
    assert tab._sound_volume.value() == 25
    assert tab._sound_volume_label.text() == "25%"
    assert tab.pet_window() is None             # showing creates nothing


def test_sound_choices_reach_the_pet(tab, monkeypatch):
    tab._pet_window = pet = _Pet()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a: ("C:/Sounds/up.wav", ""))
    tab._sounds_check.setChecked(True)
    tab._sound_volume.setValue(40)
    tab._choose_sound("drag")
    assert tab._sound_files["drag"].text() == "up.wav"
    tab._sound_clear["drag"].click()
    assert pet.calls == [("enabled", True), ("volume", pytest.approx(0.4)),
                         ("drag", "C:/Sounds/up.wav"), ("drag", "")]
    assert tab._sound_files["drag"].text() == "(silent)"


def test_a_cancelled_file_dialog_changes_nothing(tab, monkeypatch):
    tab._pet_window = pet = _Pet()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a: ("", ""))
    tab._choose_sound("click")
    assert pet.calls == []


# ---- dialogue --------------------------------------------------------


def test_dialogue_settings_wait_for_a_character(tab):
    assert not tab._dialogue_box.isEnabled()
    tab._enable_llm(True)
    tab._save_llm_server()
    tab._keep_llm_history(True)
    assert pet_settings.load()["llm_enabled"] is False


def test_a_stopped_character_keeps_its_dialogue_settings(tab):
    other = pet_roster.add_character("Second")
    tab._refresh_characters()
    _select(tab, other)
    assert tab._dialogue_box.isEnabled()
    assert not any(button.isEnabled() for button in tab._llm_buttons)
    tab._llm_enabled.setChecked(True)
    tab._llm_keep.setChecked(True)
    tab._llm_model.setText(" tiny ")
    tab._llm_model.editingFinished.emit()
    saved = pet_settings.load(other)
    assert (saved["llm_enabled"], saved["llm_keep_history"], saved["llm_model"]) == (
        True, True, "tiny")
    assert pet_settings.load()["llm_enabled"] is False
    _select(tab, MAIN)
    assert not tab._llm_enabled.isChecked()
    assert tab._llm_model.text() == DEFAULT_MODEL
    _select(tab, other)
    tab._llm_keep.setChecked(False)
    assert pet_settings.load(other)["llm_history"] == []


def test_a_running_character_switches_its_dialogue(tab):
    tab._pet_window = pet = _Pet()
    _select(tab, MAIN)
    assert all(button.isEnabled() for button in tab._llm_buttons)
    tab._llm_enabled.setChecked(True)
    assert pet._llm.is_enabled()
    tab._llm_model.setText("tiny")
    tab._llm_model.editingFinished.emit()
    assert pet._llm.ensure_client().model() == "tiny"
    tab._llm_enabled.setChecked(False)
    assert not pet._llm.is_enabled()


def test_an_unsafe_server_is_refused_and_put_back(tab):
    tab._pet_window = _Pet()
    _select(tab, MAIN)
    tab._llm_server.setText("http://example.com")
    tab._llm_server.editingFinished.emit()
    assert "https://" in tab._status.text()
    assert tab._llm_server.text() == DEFAULT_BASE_URL
    assert pet_settings.load()["llm_base_url"] == DEFAULT_BASE_URL


def test_a_bad_saved_server_unticks_the_switch(tab):
    pet_settings.update(llm_base_url="http://example.com")
    tab._pet_window = _Pet()
    _select(tab, MAIN)
    tab._llm_enabled.setChecked(True)
    assert not tab._llm_enabled.isChecked()
    assert "https://" in tab._status.text()
    assert pet_settings.load()["llm_enabled"] is False


def test_an_empty_field_means_the_default(tab):
    pet_settings.update(llm_model="tiny")
    _select(tab, MAIN)
    tab._llm_model.clear()
    tab._llm_model.editingFinished.emit()
    assert tab._llm_model.text() == DEFAULT_MODEL
    assert pet_settings.load()["llm_model"] == DEFAULT_MODEL
