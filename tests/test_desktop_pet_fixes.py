"""Regressions of the desktop pet: gestures, saved state, hidden pets, rules and several pets."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QKeySequence

from rigora.desktop_pet import pet_placement, pet_roster, speech_bubble
from rigora.desktop_pet import settings as pet_settings
from rigora.desktop_pet.edge_snap import Rect, ScreenInfo
from rigora.desktop_pet.hotkey_manager import is_valid_spec, to_pynput_spec
from rigora.desktop_pet.idle_minigame import IdleMinigameDriver
from rigora.desktop_pet.llm_dialogue import STATE_CANCELLED, STATE_OFFLINE, LlmDialogueClient
from rigora.desktop_pet.music_rhythm import MusicRhythmDriver
from rigora.desktop_pet.pet_behavior import BehaviorEngine
from rigora.desktop_pet.pet_companions import CompanionManager
from rigora.desktop_pet.pet_interaction import PetInteraction
from rigora.desktop_pet.pet_screens import placement_fields
from rigora.desktop_pet.pet_window import PetWindow
from rigora.puppet.document import Parameter, PuppetDocument
from rigora.system.settings import user_setting_dict


@pytest.fixture(autouse=True)
def _own_settings(monkeypatch):
    for key in (pet_settings.SETTINGS_KEY, pet_settings.EXTRAS_KEY, pet_roster.LAYOUTS_KEY):
        monkeypatch.setitem(user_setting_dict, key, {})


@pytest.fixture
def pet(qapp):
    window = PetWindow()
    yield window
    window.shutdown()
    window.deleteLater()


# ---- saved settings --------------------------------------------------------------


@pytest.mark.parametrize("broken", [
    {"opacity": float("nan"), "snap_threshold": float("inf"), "position": [float("nan"), 0]},
    {"click_sfx_volume": "loud", "pet_shadow_opacity": None, "pet_shadow_scale": [1]},
    {"hotkeys": ["x"], "click_sfx_paths": 5, "llm_model": 7, "drivers": "all",
     "relative_position": [0.5]},
])
def test_a_hand_edited_settings_file_still_opens_the_pet(qapp, broken):
    user_setting_dict[pet_settings.SETTINGS_KEY] = dict(broken, click_sfx_enabled=True)
    window = PetWindow()
    try:
        assert 0.1 <= window.pet_opacity() <= 1.0
        loaded = pet_settings.load()
        assert all(loaded[key] == pet_settings.DEFAULTS[key] for key in broken
                   if key not in ("drivers", "relative_position", "position"))
        assert "relative_position" not in loaded
    finally:
        window.shutdown()
        window.deleteLater()


def test_a_removed_binding_stays_removed_and_loading_never_edits_the_store():
    pet_settings.update(hotkeys={"speak_now": "ctrl+1", "toggle_lock": "ctrl+2"})
    pet_settings.update(hotkeys={"speak_now": "ctrl+1"})
    assert pet_settings.load()["hotkeys"] == {"speak_now": "ctrl+1"}
    pet_settings.load()["hotkeys"]["speak_now"] = "ctrl+9"
    assert pet_settings.load()["hotkeys"] == {"speak_now": "ctrl+1"}


def test_a_driver_toggle_keeps_what_others_saved_meanwhile(pet):
    pet_settings.update(drivers={"mouse_gaze": True}, llm_enabled=True)
    pet.set_auto_blink_enabled(False)
    assert pet_settings.load()["drivers"]["mouse_gaze"] is True
    assert pet.llm_dialogue_enabled()


# ---- hotkeys ---------------------------------------------------------------------


@pytest.mark.parametrize("qt_key,name", [
    ("Ctrl+PgUp", "<page_up>"), ("Ctrl+Del", "<delete>"), ("Ctrl+Return", "<enter>"),
    ("Ctrl+Ins", "<insert>"), ("Ctrl+Esc", "<esc>"), ("Ctrl+Print", "<print_screen>"),
    ("Ctrl++", "+"), ("Ctrl+F12", "<f12>"),
])
def test_qt_key_names_become_pynput_names(qapp, qt_key, name):
    assert to_pynput_spec(QKeySequence(qt_key).toString()) == f"<ctrl>+{name}"


def test_keys_pynput_does_not_know_are_refused():
    assert not is_valid_spec("Ctrl+Launch Mail")
    assert not is_valid_spec("Ctrl+K, Ctrl+P")


def test_enabled_hotkeys_listen_again_after_a_restart(qapp, monkeypatch):
    started = []
    monkeypatch.setattr("rigora.desktop_pet.hotkey_manager.GlobalHotkeyManager.start",
                        lambda self: started.append(self.bindings()) or True)
    pet_settings.update(hotkeys_enabled=True, hotkeys={"speak_now": "ctrl+alt+9"})
    window = PetWindow()
    try:
        assert len(started) == 1
        assert started[0]["speak_now"] == "ctrl+alt+9"
    finally:
        window.shutdown()
        window.deleteLater()


# ---- dragging --------------------------------------------------------------------


class _Host:
    """What the gesture code asks of the window, which follows the pointer."""

    def __init__(self) -> None:
        self.at, self.log, self.saved = QPoint(100, 100), [], []
        self.moved = SimpleNamespace(emit=lambda *xy: self.log.append(("moved", xy)))
        self.hit_triggered = SimpleNamespace(emit=lambda area: self.log.append(("click", area)))

    def click_through_enabled(self): return False
    def anchor_locked(self): return False
    def snap_threshold(self): return 0
    def pos(self): return self.at
    def move(self, point): self.at = point
    def document(self): return PuppetDocument()
    def canvas(self):
        return SimpleNamespace(setCursor=lambda _c: None, unsetCursor=lambda: None,
                               _deformed_vertices={})
    def play_random_motion_in_group(self, group): self.log.append(("motion", group))
    def reanchor_speech(self): pass
    def speak_click_response(self, *_args): pass
    def _notify_user_activity(self): pass
    def _play_sfx(self, _event): pass
    def _persist(self, **fields): self.saved.append(fields)


@pytest.fixture
def gesture(monkeypatch):
    monkeypatch.setattr(pet_placement, "apply_edge_snap", lambda _host: None)
    monkeypatch.setattr(pet_placement, "placement_fields", lambda host: {"at": host.pos()})
    host = _Host()
    return host, PetInteraction(host)


def _mouse(host, x, y, *, buttons=Qt.MouseButton.LeftButton):
    where = QPoint(x, y)
    return SimpleNamespace(button=lambda: Qt.MouseButton.LeftButton, buttons=lambda: buttons,
                           globalPosition=lambda: QPointF(where),
                           position=lambda: QPointF(where - host.pos()))


def test_a_drag_ends_as_a_landing_not_as_a_click(gesture):
    host, hand = gesture
    hand._on_press(_mouse(host, 150, 150))
    hand._on_move(_mouse(host, 250, 180))
    hand._on_release(_mouse(host, 250, 180))
    assert host.at == QPoint(200, 130)
    assert host.saved == [{"at": QPoint(200, 130)}]
    assert host.log == [("motion", "Drag"), ("moved", (200, 130)), ("motion", "Land")]


def test_a_click_with_a_shaky_hand_does_not_move_the_pet(gesture):
    host, hand = gesture
    hand._on_press(_mouse(host, 150, 150))
    hand._on_move(_mouse(host, 152, 151))
    hand._on_release(_mouse(host, 152, 151))
    assert host.at == QPoint(100, 100)
    assert host.saved == []
    assert host.log == [("click", "")]


def test_a_drag_whose_release_was_missed_ends_with_the_next_move(gesture):
    host, hand = gesture
    hand._on_press(_mouse(host, 150, 150))
    hand._on_move(_mouse(host, 200, 150))
    hand._on_move(_mouse(host, 900, 900, buttons=Qt.MouseButton.NoButton))
    assert not hand.dragging
    assert host.at == QPoint(150, 100)
    assert host.saved == [{"at": QPoint(150, 100)}]


# ---- screens ---------------------------------------------------------------------


def _screen(name, x, y, w, h, scale=1.0):
    area = QRect(x, y, w, h)
    return SimpleNamespace(name=lambda: name, geometry=lambda: area, devicePixelRatio=lambda: scale,
                           availableGeometry=lambda: area)


def _two_screens(monkeypatch, module=pet_placement):
    primary, left = _screen("A", 0, 0, 1000, 800), _screen("B", -1500, 0, 1000, 600, 1.5)
    monkeypatch.setattr(module, "QGuiApplication", SimpleNamespace(
        screens=lambda: [primary, left], primaryScreen=lambda: primary,
        screenAt=lambda point: next((s for s in (primary, left)
                                     if s.geometry().contains(point)), None)))
    return primary, left


def test_a_pet_over_an_edge_stays_on_the_screen_it_is_mostly_on(monkeypatch):
    primary, left = _two_screens(monkeypatch)
    window = SimpleNamespace(geometry=lambda: QRect(-1600, -20, 320, 480))
    assert pet_placement.screen_of(window) is left      # its corner is on no screen
    window.geometry = lambda: QRect(5000, 5000, 320, 480)
    assert pet_placement.screen_of(window) is primary


def test_the_fullscreen_check_compares_physical_pixels(monkeypatch):
    _two_screens(monkeypatch)
    window = SimpleNamespace(geometry=lambda: QRect(-1400, 50, 320, 480))
    assert pet_placement.screen_rect_for_detector(window) == QRect(-1500, 0, 1500, 900)


def test_a_bubble_stays_on_the_screen_left_of_the_primary(qapp, monkeypatch):
    _two_screens(monkeypatch, speech_bubble)
    bubble = speech_bubble.SpeechBubble()
    try:
        bubble.resize(200, 80)
        for anchor, inside in ((QRect(-1500, 300, 60, 100), True), (QRect(-560, 5, 60, 100), True)):
            bubble._anchor_rect = anchor
            bubble._reposition_to_anchor()
            area = QRect(-1500, 0, 1000, 600)
            assert area.contains(QRect(bubble.pos(), bubble.size())) is inside
    finally:
        bubble.deleteLater()


def test_the_saved_place_includes_the_spot_on_the_work_area():
    fields = placement_fields(Rect(900, 0, 100, 100), [ScreenInfo("A", Rect(0, 0, 1000, 800))])
    assert fields == {"position": [900, 0], "screen_name": "A", "relative_position": [1.0, 0.0]}
    assert placement_fields(Rect(1, 2, 3, 4), []) == {"position": [1, 2]}


# ---- hidden pets -----------------------------------------------------------------


def test_a_pet_that_was_never_shown_animates_nothing(pet):
    pet.load_document(PuppetDocument(parameters=[Parameter("ParamAngleX", -1, 1, 0)]))
    timers = pet._driver_timers()
    assert timers
    assert not any(timer.isActive() for timer in timers)
    pet.set_mouse_gaze_enabled(True)            # switched on while hidden: waits too
    gaze = pet._mouse_gaze._timer
    assert not gaze.isActive()
    pet.set_auto_blink_enabled(False)
    pet._resume_hidden_drivers()
    assert gaze.isActive()
    assert pet._idle_driver._timer.isActive()
    assert not pet._input_engine._blink_timer.isActive()        # switched off while hidden


def test_a_new_scripts_start_rule_waits_until_the_pet_is_visible(pet, tmp_path, monkeypatch):
    path = tmp_path / "hello.petscript.json"
    path.write_text(json.dumps({"behaviors": {"rules": [
        {"id": "hi", "on": "start", "do": [{"say": "Hi"}]}]}}), encoding="utf-8")
    fired = []
    monkeypatch.setattr(pet, "fire_behavior", fired.append)
    assert pet.load_script_file(path)
    assert fired == []
    monkeypatch.setattr(pet, "isVisible", lambda: True)
    pet._run_start_rule()
    pet._run_start_rule()
    assert fired == ["start"]
    again = PetWindow()             # the script restored at the next launch
    try:
        assert again._start_rule_pending
    finally:
        again.shutdown()
        again.deleteLater()


def test_dropping_a_broken_rig_says_so(pet, tmp_path, monkeypatch):
    broken = tmp_path / "broken.puppet"
    broken.write_bytes(b"not a rig")
    said, events = [], []
    monkeypatch.setattr(pet, "_show_speech", said.append)
    monkeypatch.setattr(pet, "fire_behavior", events.append)
    pet.hit_triggered.connect(events.append)
    pet.handle_dropped_paths([broken])
    assert "broken.puppet" in said[0]
    assert events == []


# ---- behaviour rules -------------------------------------------------------------


def _engine(*rules):
    clock = [0.0]
    return BehaviorEngine({"rules": list(rules)}, clock=lambda: clock[0]), clock


def test_a_short_idle_rule_does_not_starve_a_long_one_and_beats_are_not_activity():
    engine, clock = _engine({"id": "a", "on": "idle:10", "do": [{"say": "short"}]},
                            {"id": "b", "on": "idle:25", "do": [{"say": "long"}]})
    said = []
    for second in range(1, 31):
        clock[0] = float(second)
        engine.fire("beat")
        said += [(second, step.value) for step in engine.tick()]
    assert said == [(10, "short"), (20, "short"), (25, "long"), (30, "short")]
    engine.fire("click:head")
    clock[0] = 39.0
    assert engine.tick() == []


def test_a_state_entered_at_once_does_not_wait_for_the_rest_of_the_rule():
    engine, _clock = _engine(
        {"id": "pat", "on": "click:head",
         "do": [{"state": "happy"}, {"wait": 8}, {"say": "later"}]},
        {"id": "smile", "on": "state:happy", "do": [{"say": "now"}]})
    delays = {s.value: s.delay for s in engine.fire("click:head") if s.kind == "say"}
    assert delays == {"later": 8.0, "now": 0.0}


def test_a_state_emitted_after_a_wait_changes_after_the_wait():
    engine, clock = _engine(
        {"id": "a", "on": "click:head", "do": [{"wait": 5}, {"emit": "calm"}]},
        {"id": "b", "on": "calm", "do": [{"state": "sleepy"}]})
    engine.fire("click:head")
    assert engine.state == "idle"
    clock[0] = 5.0
    engine.tick()
    assert engine.state == "sleepy"


def test_conditions_set_to_null_are_ignored():
    engine, _clock = _engine({"id": "a", "on": "beat", "do": [{"say": "x"}],
                              "when": {"weekdays": None, "chance": None, "hours": None}})
    assert engine.fire("beat")


# ---- several characters ----------------------------------------------------------


def test_copied_settings_reach_a_running_character(qapp):
    target = pet_roster.add_character("Two")
    pet_settings.update(size_preset="small", opacity=0.5, anchor_locked=True, speech_enabled=False,
                        drivers={"auto_blink": False, "webcam_tracking": True})
    window = PetWindow(target)
    manager = CompanionManager(window_factory=lambda _pid: window, show=False)
    try:
        manager.start(target)
        manager.copy_settings(pet_settings.DEFAULT_PET_ID, target)
        assert (window.width(), window.anchor_locked(), window.speech_enabled()) == (200, True, False)
        assert not window._input_engine.blink_enabled()
        assert window._webcam_tracker is None           # copying never starts a camera
        assert pet_settings.load(target)["opacity"] == 0.5
    finally:
        manager.shutdown()


def test_a_character_without_its_rig_or_a_bad_file_is_reported(qapp, tmp_path):
    pet_id = pet_roster.add_character("Two")
    pet_settings.update(pet_id, last_rig_path=str(tmp_path / "gone.puppet"))
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    manager = CompanionManager(show=False)
    failed = []
    manager.rig_failed.connect(lambda *args: failed.append(args))
    assert not manager.change_script(pet_id, bad)
    assert not manager.change_rig(pet_id, bad)
    assert pet_settings.load(pet_id)["script_path"] == ""
    manager.start(pet_id)
    manager.shutdown()
    assert failed == [(pet_id, str(tmp_path / "gone.puppet"))]


def test_a_layout_also_puts_the_main_character_back():
    moves = []
    primary = SimpleNamespace(x=lambda: 700, y=lambda: 500, width=lambda: 100, height=lambda: 100,
                              move=lambda x, y: moves.append((x, y)))
    manager = CompanionManager(primary=lambda: primary, show=False,
                               screens=lambda: [ScreenInfo("A", Rect(0, 0, 1000, 800))])
    pet_settings.update(position=[50, 60])
    pet_roster.save_layout("desk")
    pet_settings.update(position=[700, 500])
    manager.restore_layout("desk")
    assert moves == [(50, 60)]


# ---- live input and dialogue -----------------------------------------------------


class _ArbitratedCanvas:
    def __init__(self) -> None:
        self.submitted = []

    def document(self): return object()

    def parameter_values(self):
        return dict.fromkeys(("ParamAngleX", "ParamAngleY", "ParamAngleZ", "ParamBodyAngleZ"), 0.0)

    def submit_input(self, source, values, *, force=False):
        self.submitted.append(source)
        return values

    def set_parameter_values(self, _values):
        raise AssertionError("live input must go through the arbiter")


def test_the_minigame_and_music_rhythm_do_not_fight_other_inputs(qapp):
    canvas = _ArbitratedCanvas()
    game, music = IdleMinigameDriver(canvas), MusicRhythmDriver(canvas)
    game._maybe_pick_new_target()
    game._reset_gaze_to_neutral()
    music._enabled = True
    music.tick_once()
    music._reset_params()
    assert canvas.submitted == ["idle", "idle", "music", "music"]


@pytest.mark.parametrize("answer", [ValueError("no json"), RuntimeError("bad reply"),
                                    {"models": 5}, ["list"]])
def test_a_connection_check_always_ends(qapp, monkeypatch, answer):
    def reply(*_args, **_kwargs):
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr("rigora.desktop_pet.llm_dialogue.get_json", reply)
    client = LlmDialogueClient()
    client._run_check(client._generation)
    assert client.state == STATE_OFFLINE
    client._set_status("checking")
    client.cancel()
    assert client.state == STATE_CANCELLED
