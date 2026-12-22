"""R5 acceptance with real, natively hidden pet windows, invoked by verify_gui.py.

Two companion characters run as real :class:`PetWindow` objects with their
own GL contexts, kept off the desktop with ``WA_DontShowOnScreen``. Checks:
independent start/stop, changing outfit (rig) and script, located script
errors, repeated schedules and self-triggering rules staying bounded, an
unreachable local LLM backing off instead of retrying forever, hidden pause,
idle frame pacing, screen recovery and that a full close leaves no timers or
threads. Native placement on real monitors, click-through and the tray are
not covered and stay a hands-on check.
"""
from __future__ import annotations

import ctypes
import json
import socket
import threading
import time
from pathlib import Path


def _require(value, message):
    if not value:
        raise RuntimeError(message)


def _pump(app, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)


def _hidden_window(pet_id):
    from PySide6.QtCore import Qt

    from rigora.desktop_pet.pet_window import PetWindow
    window = PetWindow(pet_id)
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    return window


def _closed_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _hidden_from_desktop(pet) -> bool:
    user32 = ctypes.windll.user32
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    return not user32.IsWindowVisible(int(pet.winId()))


def _start_two(app, manager, ids: list[str], imeru: Path) -> tuple[list, dict]:
    """Start both characters from one rig, which is parsed only once."""
    from rigora.desktop_pet import settings as pet_settings
    from rigora.desktop_pet.pet_resources import shared_rigs
    for pet_id in ids:
        # Speech bubbles are separate top-level windows: keep them off so
        # nothing appears on the desktop during verification. A full-screen program
        # on this computer would hide the pets and stop their timers.
        pet_settings.update(pet_id, last_rig_path=str(imeru), speech_enabled=False,
                            hide_on_fullscreen=False,
                            llm_base_url=f"http://127.0.0.1:{_closed_port()}")
    hits = shared_rigs.hits
    pets = [manager.start(pet_id) for pet_id in ids]
    _pump(app, 1.0)
    for pet_id, pet in zip(ids, pets, strict=True):
        _require(_hidden_from_desktop(pet), f"pet {pet_id} became desktop-visible")
        _require(pet.document() is not None and bool(pet.document().drawables),
                 f"pet {pet_id} did not load its rig")
    _require(shared_rigs.hits > hits, "the second character re-parsed the rig")
    textures = [next(iter(pet.document().textures.values())) for pet in pets]
    _require(textures[0] is textures[1], "texture bytes are not shared between characters")
    stats = manager.stats()
    _require(all(s["gl_textures"] > 0 for s in stats.values()),
             f"a character has no GL textures: {stats}")
    shown = ("drawables", "texture_bytes", "gl_textures", "active_timers")
    return pets, {pet_id: {key: s[key] for key in shown} for pet_id, s in stats.items()}


_RULES = [
    {"id": "pat", "on": "click:*", "cooldown": 2,
     "do": [{"motion_group": "Idle"}, {"wait": 30}, {"say": "later"}]},
    {"id": "tick", "on": "every:0.2", "max_per_minute": 3, "do": [{"say": "."}]},
    {"id": "echo", "on": "ping", "do": [{"say": "x"}, {"emit": "ping"}]},
]


def _write_script(path: Path, rules: list[dict]) -> Path:
    path.write_text(json.dumps({"behaviors": {"rules": rules}}), encoding="utf-8")
    return path


def _check_behaviors(app, manager, pet_id: str, root: Path) -> dict:
    """Rules run and stay bounded; a broken script is refused and the good one kept."""
    pet = manager.windows[pet_id]
    _require(manager.change_script(pet_id, _write_script(root / "verify.petscript.json", _RULES)),
             "behavior script was refused")
    broken = _write_script(root / "broken.petscript.json",
                           [{"on": "click:*", "do": [{"run": "cmd"}]}])
    _require(not pet.load_script_file(broken), "a broken script was accepted")
    _require(pet.behavior_engine().active, "the refused script replaced the good one")
    steps = pet.fire_behavior("click:head")
    _require([s.kind for s in steps] == ["motion_group", "say"]
             and pet.pending_behavior_actions() == 1, "click rule did not run")
    echo = pet.fire_behavior("ping")
    _require(0 < len(echo) <= 8, f"self-triggering rule was not bounded ({len(echo)})")
    fired = 0
    deadline = time.monotonic() + 2.5
    while time.monotonic() < deadline:
        fired += len(pet.behavior_engine().tick())
        _pump(app, 0.05)
    _require(fired <= 3, f"a repeating schedule ran {fired} times in a minute")
    pet.stop_behaviors()
    _require(pet.pending_behavior_actions() == 0 and pet.fire_behavior("click:head") == [],
             "safe stop left actions running")
    return {"click": True, "echo_steps": len(echo), "schedule_runs_in_2_5s": fired,
            "safe_stop": True, "broken_script_refused": True}


def _check_llm_backoff(app, pet) -> dict:
    """An unreachable local LLM fails three times, then goes offline without traffic."""
    _require(pet.set_llm_dialogue_enabled(True), "LLM dialogue could not be enabled")
    llm = pet._llm   # noqa: SLF001
    attempts = 0
    deadline = time.monotonic() + 20
    while llm.status()[0] != "offline" and time.monotonic() < deadline:
        llm.request_line("greeting")
        attempts += 1
        _pump(app, 0.5)
    _pump(app, 3.0)                       # let replaced requests finish failing
    client = llm._client   # noqa: SLF001
    before = client._failures   # noqa: SLF001
    for _ in range(5):                    # while offline: refused without network
        llm.request_line("greeting")
    _pump(app, 0.5)
    _require(client._failures == before, "an offline server was contacted again")  # noqa: SLF001
    state, detail = llm.status()
    _require(state == "offline", f"LLM state after failures: {state} {detail}")
    return {"llm_attempts_before_offline": attempts, "llm_offline_backoff": state}


def _check_independent_stop(app, manager, ids: list[str]) -> dict:
    """Stopping the first character leaves the second running."""
    pet = manager.windows[ids[1]]
    manager.stop(ids[0])
    _pump(app, 0.3)
    _require(manager.running() == [ids[1]], "stopping A affected B")
    _require(pet.resource_stats()["gl_textures"] > 0 and pet._tick.isActive(),   # noqa: SLF001
             f"B lost its resources when A stopped: {pet.resource_stats()}")
    return {"independent_stop": True}


def _check_pacing(app, pet) -> dict:
    """Hidden characters pause; idle ones draw less often."""
    pet.hide()
    _pump(app, 0.2)
    paused = len(pet._paused_while_hidden)   # noqa: SLF001
    _require(paused > 0 and not pet._tick.isActive(),   # noqa: SLF001
             "hidden character kept animating")
    pet.show()
    _pump(app, 0.3)
    _require(not pet._paused_while_hidden, "drivers were not resumed")   # noqa: SLF001
    pet._pacer.last_activity -= 60   # noqa: SLF001 - a minute without activity
    pet._apply_frame_pacing()   # noqa: SLF001
    interval = pet._tick.interval()   # noqa: SLF001
    _require(interval == 66, "idle character kept 30 fps")
    return {"hidden_pause_timers": paused, "idle_frame_interval_ms": interval}


def _check_screen_recovery(app, manager, pet_id: str) -> dict:
    """A character left far off-screen comes back."""
    from rigora.desktop_pet.pet_placement import collect_screens
    pet = manager.windows[pet_id]
    pet.move(100000, 100000)
    outcome = manager.revalidate("verify")
    _require(outcome.get(pet_id) in ("moved", "default"), f"not recovered: {outcome}")
    _require(any(s.available.x <= pet.x() < s.available.right for s in collect_screens()),
             "character still off-screen")
    bubbles = [w for w in app.topLevelWidgets()
               if type(w).__name__ == "SpeechBubble" and w.isVisible()]
    _require(not bubbles, "a speech bubble was shown on the desktop")
    return {"screen_recovery": outcome[pet_id]}


def _check_full_close(app, threads_before: int) -> dict:
    from PySide6.QtCore import QTimer
    windows = [w for w in app.allWidgets() if type(w).__name__ == "PetWindow"]
    leftover = [w for w in windows if not getattr(w, "_shutdown_complete", False)]
    timers = [t for w in windows for t in w.findChildren(QTimer) if t.isActive()]
    _pump(app, 1.0)
    extra_threads = threading.active_count() - threads_before
    result = {"windows_left": len(leftover), "timers_left": len(timers),
              "extra_threads": extra_threads}
    _require(not leftover and not timers, f"characters left behind: {result}")
    _require(extra_threads <= 0, f"{extra_threads} threads still running")
    return {"full_close": result}


def check_pet_workflow(root: Path) -> dict:
    from PySide6.QtWidgets import QApplication

    from rigora.desktop_pet import pet_roster
    from rigora.desktop_pet.pet_companions import CompanionManager
    from rigora.desktop_pet.pet_placement import collect_screens
    from rigora.system.app_paths import examples_dir

    app = QApplication.instance()
    threads_before = threading.active_count()
    imeru = examples_dir() / "puppet" / "imeru.puppet"
    manager = CompanionManager(window_factory=_hidden_window, screens=collect_screens)
    ids = [pet_roster.add_character(name) for name in ("Verify A", "Verify B")]
    try:
        (a, b), started = _start_two(app, manager, ids, imeru)
        report: dict = {"started": started}
        # Outfit change on B only.
        saved = root / "imeru-roundtrip.puppet"
        target = saved if saved.is_file() else imeru
        _require(manager.change_rig(ids[1], target), "rig change failed")
        _require(a.document() is not b.document(), "characters share one document")
        report["rig_changed"] = str(target.name)
        report["behaviors"] = _check_behaviors(app, manager, ids[1], root)
        report |= _check_llm_backoff(app, b)
        report |= _check_independent_stop(app, manager, ids)
        report |= _check_pacing(app, b)
        report |= _check_screen_recovery(app, manager, ids[1])
    finally:
        manager.shutdown()
        _pump(app, 0.5)
        for pet_id in ids:
            pet_roster.remove_character(pet_id)
    return report | _check_full_close(app, threads_before)
