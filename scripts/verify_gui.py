"""Verify native Windows GL without displaying a window or using desktop input.

Run against the installed wheel by default; --source checks this checkout.
Reports and actual framebuffer PNGs are kept in --output. The child process
has a deadline and uses temporary settings. Desktop overlays/tray are excluded.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback


_REPORT = "report.json"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def desktop_state() -> dict:
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    point = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        raise ctypes.WinError()
    return {"foreground_hwnd": user32.GetForegroundWindow(), "cursor": [point.x, point.y]}


def _hidden_editor():
    """The editor window with a native surface that is never mapped to the desktop."""
    from PySide6.QtCore import Qt
    from rigora.editor_window import EditorWindow
    window = EditorWindow()
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    window.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus)
    # Qt needs its show lifecycle to allocate a native GL surface. The above
    # DontShowOnScreen attribute prevents mapping that surface to the desktop.
    window.show()
    return window


def _is_hidden(window) -> bool:
    user32 = ctypes.windll.user32
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    return not user32.IsWindowVisible(int(window.winId()))


def _wait_for_gl(app, canvas) -> dict:
    from OpenGL.GL import GL_RENDERER, GL_VERSION, glGetString
    deadline = time.monotonic() + 10
    while canvas.context() is None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    require(canvas.context() is not None and canvas.context().isValid(), "No native GL context")
    canvas.makeCurrent()
    names = {"renderer": glGetString(GL_RENDERER).decode(),
             "version": glGetString(GL_VERSION).decode()}
    canvas.doneCurrent()
    return names


def _frame(canvas, path: Path) -> dict:
    """Render the character, check that it shows and save the picture."""
    import numpy as np
    from PySide6.QtGui import QImage
    image = canvas.render_offscreen_puppet(512, 512)
    require(image is not None and not image.isNull(), "Empty GL export")
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = (
        np.frombuffer(rgba.constBits(), dtype=np.uint8)
        .reshape(512, rgba.bytesPerLine())[:, :2048]
        .reshape(512, 512, 4)
    )
    alpha = pixels[:, :, 3]
    opaque = int(np.count_nonzero(alpha))
    require(1000 < opaque < 512 * 512, f"Missing character/transparency: {opaque}")
    require(len(np.unique(pixels[alpha > 0, :3], axis=0)) > 50,
            "Framebuffer lacks textured character")
    require(image.save(str(path)), f"{path.name} could not be written")
    return {"sha256": hashlib.sha256(pixels.tobytes()).hexdigest(),
            "nontransparent_pixels": opaque}


def _check_playback(editor) -> None:
    """A motion moves its parameter to the interpolated value."""
    from rigora.puppet.document import Motion, MotionSegment, MotionTrack
    canvas = editor.canvas()
    parameter = canvas.document().parameter("ParamAngleX")
    segment = MotionSegment("linear", (0.0, parameter.default), (1.0, parameter.max))
    player = editor._motion_dock.player()   # noqa: SLF001
    player.set_motion(Motion("verification", 1.0, tracks=[MotionTrack(parameter.id, [segment])]))
    player.play()
    require(player.is_playing(), "The motion did not play")
    player.seek(0.75)
    expected = parameter.default + 0.75 * (parameter.max - parameter.default)
    require(abs(canvas.parameter_values()[parameter.id] - expected) < 1e-5,
            "Motion parameter did not reach its expected interpolated value")
    player.pause()


def _check_rendering(editor, output: Path, saved: Path, report: dict) -> None:
    """Open, draw, animate, save and reopen the bundled character."""
    from rigora.system.app_paths import examples_dir
    canvas = editor.canvas()
    require(editor.open_puppet(str(examples_dir() / "puppet" / "imeru.puppet")),
            "Packaged Imeru could not be opened")
    report["drawables"] = len(canvas.document().drawables)
    require(report["drawables"] > 0, "The packaged Imeru has no drawables")
    report["neutral"] = _frame(canvas, output / "imeru-neutral.png")
    _check_playback(editor)
    report["animated"] = _frame(canvas, output / "imeru-animated.png")
    require(report["animated"]["sha256"] != report["neutral"]["sha256"],
            "Motion did not change rendered pixels")
    canvas.reset_parameters()
    require(editor.save_puppet(str(saved)), "The character could not be saved")
    require(editor.open_puppet(str(saved)), "The saved character could not be opened")
    require(len(canvas.document().drawables) == report["drawables"],
            "Save/reopen changed the number of drawables")
    report["roundtrip"] = _frame(canvas, output / "imeru-roundtrip.png")
    require(report["roundtrip"]["sha256"] == report["neutral"]["sha256"],
            "Save/reopen changed neutral frame")


def _check_editor_workflows(window, root: Path, report: dict) -> None:
    from verify_animation_workflow import check_animation_workflow
    from verify_asset_workflow import check_asset_workflow
    from verify_live_workflow import check_live_workflow
    from verify_rig_workflow import check_rig_workflow
    report["asset_workflow"] = check_asset_workflow(window, root)
    report["rig_workflow"] = check_rig_workflow(window, root)
    report["animation_workflow"] = check_animation_workflow(window, root)
    report["live_workflow"] = check_live_workflow(window, root)


def _check_pet_page(window) -> None:
    """The Desktop Pet tab builds its controls and shows no character by itself."""
    from rigora.desktop_pet import PetTrayIcon
    require(window._pet is None, "The Desktop Pet tab was built before use")   # noqa: SLF001
    # Only the OS tray is suppressed; PetWorkspace itself is real.
    available = PetTrayIcon.is_available
    PetTrayIcon.is_available = staticmethod(lambda: False)
    try:
        window.tabs.setCurrentIndex(1)
    finally:
        PetTrayIcon.is_available = staticmethod(available)
    pet = window._pet   # noqa: SLF001
    require(pet is not None and pet.pet_window() is None,
            "The Desktop Pet tab is missing or started a character")


def _check_shutdown(app, window, report: dict) -> None:
    """Shutting down twice is safe and leaves no timer running."""
    from PySide6.QtCore import QTimer
    window.shutdown()
    window.shutdown()
    window.close()
    app.processEvents()
    active = [type(timer.parent()).__name__ for timer in window.findChildren(QTimer)
              if timer.isActive()]
    report["active_timers_after_close"] = active
    require(not active, f"Timers survived shutdown: {active}")
    report["shutdown"] = True


def _dispose(app, window) -> None:
    from PySide6.QtCore import QCoreApplication, QEvent
    from rigora.system import settings
    window.shutdown()
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    settings.flush()


def verify(output: Path, *, workflows: bool = True) -> dict:
    import rigora
    from PySide6.QtWidgets import QApplication
    from rigora.system import settings

    settings.configure()
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    report = {"package": str(Path(rigora.__file__).resolve()), "platform": app.platformName()}
    root = Path(os.environ["RIGORA_DATA_DIR"])
    before = desktop_state()
    window = _hidden_editor()
    hidden = _is_hidden(window)
    try:
        report["gl"] = _wait_for_gl(app, window.editor.canvas())
        require(hidden, "Verification window became desktop-visible")
        _check_rendering(window.editor, output, root / "roundtrip.puppet", report)
        from verify_editor_session import check_editor_session
        report["editor_session"] = check_editor_session(window, root)
        if workflows:
            _check_editor_workflows(window, root, report)
        _check_pet_page(window)
        report["pet_control_page"] = True
        if workflows:
            from verify_pet_workflow import check_pet_workflow
            report["pet_workflow"] = check_pet_workflow(root)
        _check_shutdown(app, window, report)
    finally:
        _dispose(app, window)
        after = desktop_state()
        report["desktop_observation"] = {
            "before": before, "after": after, "unchanged": before == after,
            "window_was_native_hidden": hidden}
        _write_report(output, report)
    report["excluded"] = ["visible desktop overlay", "system tray", "camera", "microphone",
                          "network outputs"]
    report["status"] = "passed"
    return report


def _write_report(output: Path, report: dict) -> str:
    text = json.dumps(report, indent=2)
    (output / _REPORT).write_text(text, encoding="utf-8")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".audit/native-gui"))
    parser.add_argument("--source", action="store_true")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--skip-workflows", action="store_true",
                        help="only render, round-trip and shut down (no R2-R5 workflow checks)")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        parser.error("This background native-GL verifier requires Windows")
    if not args.worker:
        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker",
            "--output",
            str(output),
        ]
        if args.source:
            command.append("--source")
        if args.skip_workflows:
            command.append("--skip-workflows")
        try:
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=420,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except subprocess.TimeoutExpired:
            print("Native GUI verification exceeded 420 seconds", file=sys.stderr)
            return 1
        (output / "process.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        print(result.stdout, end="")
        print(result.stderr, end="", file=sys.stderr)
        return result.returncode
    if args.source:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    (output / _REPORT).unlink(missing_ok=True)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    with tempfile.TemporaryDirectory(prefix="rigora-gui-") as temporary:
        os.environ["RIGORA_DATA_DIR"] = temporary
        os.environ["RIGORA_SETTINGS_PATH"] = str(Path(temporary) / "settings.json")
        try:
            report = verify(output, workflows=not args.skip_workflows)
        except Exception:  # noqa: BLE001 - any failure goes into the report
            report_file = output / _REPORT
            report = (
                json.loads(report_file.read_text(encoding="utf-8")) if report_file.exists() else {}
            )
            report.update(status="failed", traceback=traceback.format_exc())
        print(_write_report(output, report))
        return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
