"""Regressions of the dependency installer, settings and local model connection."""
from __future__ import annotations

import http.server
import json
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QDialog, QWidget
from shiboken6 import delete

from rigora.dependencies import pip_install_dialog, pip_installer, python_finder
from rigora.dependencies.live_process import LiveProcessMixin
from rigora.dependencies.worker_retirement import _RETIRING, retire_workers
from rigora.system import settings
from rigora.system.local_llm import get_json, post_json

SILENT = [sys.executable, "-c", "import time; time.sleep(60)"]


class _Runner(LiveProcessMixin, QThread):
    log = Signal(str)

    def __init__(self, timeout: float):
        super().__init__()
        self.timeout, self.code = timeout, None

    def run(self) -> None:
        self.code = self._run_with_live_output(SILENT, timeout=self.timeout)


# ---- child processes ---------------------------------------------------------------


def test_a_silent_child_is_ended_at_its_deadline(qapp):
    runner = _Runner(0.5)
    started = time.monotonic()
    runner.start()
    assert runner.wait(20_000)
    assert runner.code == -1
    assert time.monotonic() - started < 15


def test_stop_ends_a_silent_child(qapp):
    runner = _Runner(60)
    runner.start()
    deadline = time.monotonic() + 10
    while runner._proc is None and time.monotonic() < deadline:
        time.sleep(0.01)
    child = runner._proc
    runner.stop()
    assert runner.wait(20_000)
    assert runner.code == -1
    assert child.poll() is not None


@pytest.mark.parametrize("worker", [pip_installer._InstallWorker,
                                    pip_installer._DownloadPythonWorker])
def test_both_installer_workers_can_be_stopped(worker):
    assert worker.stop is LiveProcessMixin.stop
    assert worker._run_with_live_output is LiveProcessMixin._run_with_live_output


def test_a_folder_that_cannot_be_created_is_reported(qapp, monkeypatch):
    worker = pip_installer._InstallWorker(["a"], sys.executable)

    def refuse():
        raise PermissionError("read-only")
    monkeypatch.setattr(worker, "_frozen_target_args", refuse)
    results = []
    worker.result_ready.connect(lambda ok, message: results.append((ok, message)))
    worker.run()
    assert results == [(False, "read-only")]


def test_a_cancelled_download_stops_between_chunks(qapp, monkeypatch):
    reads = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size):
            reads.append(True)
            return b"x"
    monkeypatch.setattr(pip_installer, "_https_urlopen", lambda _req, timeout: Response())
    worker = pip_installer._DownloadPythonWorker()
    worker.isInterruptionRequested = lambda: len(reads) == 3
    results = []
    worker.result_ready.connect(lambda ok, message: results.append((ok, message)))
    assert worker._download_verified("https://example.invalid/x", "0", "x") is None
    assert len(reads) == 3
    assert results == [(False, "Download cancelled")]


# ---- choosing an interpreter -------------------------------------------------------


def test_the_running_interpreter_matches_its_own_tag():
    found = subprocess.run([sys.executable, "-c", python_finder._BUILD_TAG_CODE],
                           capture_output=True, check=True, encoding="utf-8")
    assert found.stdout.strip() == python_finder._build_tag()


@pytest.mark.parametrize("tag,usable", [
    (None, True), ("cpython 3.9 64 False False", False), ("cpython 3.12 32 False False", False),
])
def test_a_packaged_application_needs_its_own_kind_of_python(monkeypatch, tag, usable):
    asked = []

    def run(args, **_kwargs):
        asked.append(args[1])
        answer = tag or python_finder._build_tag()
        return subprocess.CompletedProcess(args, 0, f"{answer}\n", "")
    monkeypatch.setattr(python_finder.subprocess, "run", run)
    monkeypatch.setattr(python_finder, "_is_frozen", lambda: True)
    assert python_finder._verify_python("python.exe") is usable
    assert asked == (["-c", "-m"] if usable else ["-c"])


# ---- closing the dialog ------------------------------------------------------------


def test_results_that_arrive_after_closing_start_nothing(qapp, monkeypatch):
    ready, started = [], []
    dialog = pip_installer.InstallDependenciesDialog(
        None, [("late_mod", "late-pip")], on_success=lambda: ready.append(True))
    monkeypatch.setattr(dialog, "_start_package_install", started.append)
    monkeypatch.setattr(dialog, "_start_python_download", lambda: started.append("download"))
    monkeypatch.setattr(pip_install_dialog, "_ImportWorker", started.append)
    dialog.reject()
    dialog._on_python_found("python.exe")
    dialog._on_python_found(None)
    dialog._on_python_downloaded(True, "python.exe")
    dialog._on_finished(True, "done")
    dialog._on_import_done()
    assert started == []
    assert ready == []
    assert dialog.result() == QDialog.DialogCode.Rejected
    dialog.deleteLater()


def test_a_worker_outlives_the_dialog_its_parent_deleted(qapp):
    class Quick(QThread):
        def run(self):
            time.sleep(0.05)
    owner, worker, told = QWidget(), Quick(), []
    worker.start()
    delete(owner)
    retire_workers(owner, [worker], lambda: told.append(True), cancel=False)
    deadline = time.monotonic() + 10
    while any(worker in item._workers for item in _RETIRING) and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert told == []
    assert not any(worker in item._workers for item in _RETIRING)


# ---- settings, start-up and the local model ----------------------------------------


def test_loading_settings_again_keeps_the_last_change(tmp_path, monkeypatch):
    before = dict(settings.user_setting_dict)
    for name in ("_path", "_autosave"):      # put back once the test is over
        monkeypatch.setattr(settings, name, getattr(settings, name))
    path = tmp_path / "settings.json"
    try:
        settings.configure(path)
        settings.user_setting_dict["puppet_test_value"] = 7
        settings.configure(path)
        assert settings.user_setting_dict["puppet_test_value"] == 7
    finally:
        settings.cancel_pending_save()
        dict.clear(settings.user_setting_dict)
        dict.update(settings.user_setting_dict, before)


def test_the_saved_ui_scale_reaches_the_application_font(qapp, monkeypatch):
    import rigora.app
    import rigora.editor_window
    from rigora.system import ui_scale
    applied = []

    class Window:
        editor = SimpleNamespace(open_puppet=lambda _path: None)

        def __init__(self):
            applied.append("window")

        def show(self):
            pass

        shutdown = show
    monkeypatch.setattr(rigora.editor_window, "EditorWindow", Window)
    monkeypatch.setattr(ui_scale, "load_and_apply_from_settings",
                        lambda _app: applied.append("scale"))
    monkeypatch.setattr(settings, "configure", lambda: None)
    monkeypatch.setattr(settings, "flush", lambda: None)
    monkeypatch.setattr(type(qapp), "exec", lambda *_args: 0)
    assert rigora.app.main([]) == 0
    assert applied == ["scale", "window"]


def test_a_server_on_this_machine_is_asked_without_the_proxy(monkeypatch):
    class Handler(http.server.BaseHTTPRequestHandler):
        def _reply(self):
            size = int(self.headers.get("Content-Length") or 0)
            body = json.dumps({"path": self.path, "got": self.rfile.read(size).decode()})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

        do_GET = do_POST = _reply

        def log_message(self, *_args):
            pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    for name in ("http_proxy", "HTTP_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")      # nothing listens there
    try:
        url = f"http://127.0.0.1:{server.server_port}/api"
        assert get_json(url, 5) == {"path": "/api", "got": ""}
        assert post_json(url, {"a": 1}, 5) == {"path": "/api", "got": '{"a": 1}'}
    finally:
        server.shutdown()
        server.server_close()
