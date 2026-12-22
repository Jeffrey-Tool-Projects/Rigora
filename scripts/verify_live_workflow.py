"""R4 acceptance in the real hidden editor, invoked by verify_gui.py.

Nothing here opens the user's camera, microphone or a visible window. Capture
devices are replaced by scripted stand-ins at the driver boundary (``cv2``,
``mediapipe``, ``sounddevice``, ``pyvirtualcam``), while everything above that
boundary is the real editor: the tracker thread and its recovery, calibration,
arbitration on the real canvas, the hidden-canvas GL render feeding the
virtual-camera queue, and a real loopback WebSocket for the VTS API. Real
virtual-camera and NDI receivers are R4.6 and are not covered here.
"""
from __future__ import annotations

import json
import math
import socket
import sys
import threading
import time
from contextlib import ExitStack, contextmanager
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np


def _module(name, **attributes):
    """A stand-in driver module that import machinery (find_spec) accepts."""
    import importlib.machinery
    from types import ModuleType
    module = ModuleType(name)
    module.__spec__ = importlib.machinery.ModuleSpec(name, None)
    module.__dict__.update(attributes)
    return module


@contextmanager
def _stub_modules(**modules):
    """Swap only the named driver modules. ``patch.dict(sys.modules)`` would
    also drop every module first imported inside the block (PySide6 ones
    included), and a second import of a Qt module crashes."""
    saved = {name: sys.modules.get(name) for name in modules}
    sys.modules.update(modules)
    try:
        yield
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


def _require(value, message):
    if not value:
        raise RuntimeError(message)


@contextmanager
def _long_hold(canvas, seconds: float = 30.0):
    """Let one write keep a parameter for *seconds*.

    A live source writes every frame; the checks write once. On a busy computer the
    usual quarter of a second can pass before the next check looks.
    """
    arbiter = canvas.input_arbiter()
    usual, arbiter.hold = arbiter.hold, seconds
    try:
        yield
    finally:
        arbiter.hold = usual


class _Loop:
    """Pump Qt events while measuring the longest gap between timer ticks.

    ``longest`` is wall time. ``longest_cpu`` is the time this thread worked in such a
    gap, so it does not grow when other programs keep the processor busy.
    """

    def __init__(self, app):
        from PySide6.QtCore import QTimer
        self.app = app
        self.longest = self.longest_cpu = 0.0
        self._last, self._last_cpu = time.perf_counter(), time.thread_time()
        self._timer = QTimer()
        self._timer.setInterval(10)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self):
        now, cpu = time.perf_counter(), time.thread_time()
        self.longest = max(self.longest, now - self._last)
        self.longest_cpu = max(self.longest_cpu, cpu - self._last_cpu)
        self._last, self._last_cpu = now, cpu

    def run_until(self, condition, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.processEvents()
            if condition():
                return True
            time.sleep(0.005)
        return condition()

    def run_for(self, seconds: float) -> None:
        self.run_until(lambda: False, seconds)

    def stop(self):
        self._timer.stop()


class _Camera:
    """A capture device that plays ``frames`` frames and then disappears."""

    opened: list = []

    def __init__(self, index, frames):
        self.index, self.frames = index, frames
        _Camera.opened.append(index)
        self.released = False

    def isOpened(self):   # noqa: N802 - cv2 API
        return True

    def read(self):
        if self.frames <= 0:
            return False, None
        self.frames -= 1
        time.sleep(1 / 60)
        return True, np.zeros((8, 8, 3), dtype=np.uint8)

    def release(self):
        self.released = True


class _WebcamCheck:
    """The tracker, its supervisor and calibration behind scripted capture devices."""

    ANGLE = 14.0      # what the stand-in face reports for ParamAngleX

    def __init__(self, editor, loop):
        self.editor, self.loop = editor, loop
        self.canvas, self.tracker = editor.canvas(), editor._webcam   # noqa: SLF001
        self.supervisor = editor._webcam_supervisor   # noqa: SLF001
        self.frames, self.face_visible = 40, True
        self.cameras: list[_Camera] = []

    def _capture(self, index):
        self.cameras.append(_Camera(index, self.frames))
        return self.cameras[-1]

    def _detect_face(self, *_frame):
        """The landmarks of a face, as long as one is in view."""
        return np.zeros((478, 3)) if self.face_visible else None

    @contextmanager
    def stand_ins(self):
        from rigora.puppet import webcam_tracker as wt
        fake_cv2 = SimpleNamespace(VideoCapture=self._capture, cvtColor=lambda f, _c: f,
                                   COLOR_BGR2RGB=4)
        with ExitStack() as stack:
            stack.enter_context(_stub_modules(cv2=fake_cv2, mediapipe=_module("mediapipe")))
            stack.enter_context(patch.object(
                wt, "_build_face_landmarker",
                return_value=SimpleNamespace(close=lambda: None)))
            stack.enter_context(patch.object(wt, "_detect_face", self._detect_face))
            stack.enter_context(patch.object(
                wt, "landmarks_to_params", return_value={"ParamAngleX": self.ANGLE}))
            yield

    def angle(self) -> float:
        return self.canvas.parameter_values()["ParamAngleX"]

    def running(self) -> bool:
        from rigora.puppet.webcam_status import WebcamPhase
        return self.tracker.status().phase == WebcamPhase.RUNNING

    def check_calibration(self) -> dict:
        from rigora.puppet.input_calibration import Calibrator, ChannelCalibration, \
            parameter_ranges
        canvas, tracker = self.canvas, self.tracker
        profile = self.editor._input_profile   # noqa: SLF001
        angle = canvas.document().parameter("ParamAngleX")
        sensitivity = 0.5 * (angle.max - angle.default) / 10.0     # lands halfway to max
        profile.channels["ParamAngleX"] = ChannelCalibration(neutral=4.0,
                                                             sensitivity=sensitivity,
                                                             smoothing=0.0)
        profile.lost_after, profile.return_seconds = 0.2, 0.3
        tracker.set_calibrator(Calibrator(profile, parameter_ranges(canvas.document())))
        self.supervisor.request(True)
        _require(tracker.set_enabled(True), "tracker did not start")
        expected = angle.default + (self.ANGLE - 4.0) * sensitivity
        _require(self.loop.run_until(lambda: abs(self.angle() - expected) < 1e-6, 5),
                 "calibrated webcam value never reached the canvas: "
                 f"{self.angle()} vs {expected}, owners {canvas.input_arbiter().owners()}, "
                 f"status {tracker.status()}, rejected {canvas.input_arbiter().rejected}")
        return {"calibrated_value": expected}

    def check_takeover(self) -> dict:
        """A motion outranks the webcam while it holds the parameter."""
        canvas = self.canvas
        lowest = canvas.document().parameter("ParamAngleX").min
        owners = canvas.input_arbiter().owners()
        _require(owners.get("ParamAngleX") == "webcam", f"unexpected owner {owners}")
        with _long_hold(canvas):
            canvas.submit_input("motion", {"ParamAngleX": lowest})
            self.loop.run_for(0.1)
            _require(self.angle() == lowest
                     and canvas.input_arbiter().owners().get("ParamAngleX") == "motion",
                     "motion did not take over from the webcam")
        return {"motion_overrides_webcam": True}

    def check_unplugged(self) -> dict:
        """The device stops delivering frames mid-session and comes back."""
        from rigora.puppet.webcam_status import WebcamPhase
        self.frames = 60
        _require(self.loop.run_until(
            lambda: self.tracker.status().phase == WebcamPhase.DEVICE_LOST, 8),
            "lost device was not reported")
        _require(self.cameras[0].released, "lost device was not released")
        _require(self.loop.run_until(lambda: len(self.cameras) >= 2 and self.running(), 6),
                 "supervisor did not reconnect the device")
        return {"device_lost_detected": True,
                "reconnected_after_seconds": self.supervisor.delays[0]}

    def check_lost_face(self) -> dict:
        """Values ease back to the neutral pose (the parameter's default)."""
        self.face_visible = False
        default = self.canvas.document().parameter("ParamAngleX").default
        _require(self.loop.run_until(lambda: abs(self.angle() - default) < 1e-6, 3),
                 "lost tracking did not return to neutral")
        self.face_visible = True
        return {"lost_face_returns_to_neutral": True}

    def check_switch(self) -> dict:
        """Switching while capturing stops, releases and starts on the new index."""
        self.frames = 10_000
        self.loop.run_until(self.running, 3)
        before = len(self.cameras)
        self.editor.switch_camera(3)
        _require(self.loop.run_until(lambda: len(self.cameras) > before
                                     and self.cameras[-1].index == 3 and self.running(), 8),
                 "device switch did not restart on the new camera")
        _require(self.cameras[before - 1].released, "previous camera was not released on switch")
        return {"device_switch": {"to": 3, "previous_released": True}}

    def check_wake(self) -> dict:
        """Sleep shows as a jump of the wall clock against the monotonic clock."""
        self.supervisor._offset -= 3600   # noqa: SLF001 - as if the machine slept an hour
        before = len(self.cameras)
        _require(self.loop.run_until(lambda: len(self.cameras) > before and self.running(), 8),
                 "wake from sleep did not restart capture")
        return {"restart_after_wake": True}

    def check_release(self) -> dict:
        self.supervisor.request(False)
        self.tracker.set_enabled(False)
        _require(self.tracker.wait_released(3.0), "tracker thread did not exit")
        self.loop.run_until(self.tracker.can_configure, 2)
        _require(all(c.released for c in self.cameras), "a capture was left open")
        return {"threads_released": True, "captures_opened": len(self.cameras)}


def _check_webcam(editor, loop, report):
    check = _WebcamCheck(editor, loop)
    with check.stand_ins():
        for step in (check.check_calibration, check.check_takeover, check.check_unplugged,
                     check.check_lost_face, check.check_switch, check.check_wake,
                     check.check_release):
            report.update(step())
    editor.canvas().release_input("motion")


def _check_mic(editor, loop, report):
    from rigora.puppet.input_drivers import DEFAULT_MOUTH_PARAM
    streams = []

    class Stream:
        def __init__(self, **kwargs):
            self.kwargs, self.closed = kwargs, False
            streams.append(self)

        def start(self):
            pass

        def stop(self):
            pass

        def close(self):
            self.closed = True

    engine = editor._input_engine   # noqa: SLF001
    with _stub_modules(sounddevice=_module("sounddevice", InputStream=Stream)):
        editor._input_profile.mic_gate = 0.0   # noqa: SLF001
        editor._apply_calibrators()   # noqa: SLF001
        editor._lipsync_toggle.setChecked(True)   # noqa: SLF001
        _require(engine.lipsync_enabled() and streams, "lip-sync did not start")
        tone = (0.5 * np.sin(np.linspace(0, 300, 1024))).astype(np.float32).reshape(-1, 1)
        for _ in range(5):
            streams[-1].kwargs["callback"](tone, 1024, None, None)
            loop.run_for(0.02)
        mouth = editor.canvas().parameter_values().get(DEFAULT_MOUTH_PARAM, 0.0)
        _require(mouth > 0.05, f"mic audio did not open the mouth ({mouth})")
        report["mic_mouth_open"] = round(mouth, 3)
        streams[-1].kwargs["finished_callback"]()
        _require(loop.run_until(lambda: engine.mic_status()[0] == "device_lost", 2),
                 "lost microphone was not reported")
        _require(streams[0].closed, "lost microphone stream was not closed")
        _require(loop.run_until(lambda: engine.mic_status()[0] == "running"
                                and len(streams) >= 2, 4),
                 "microphone was not reconnected")
        report["mic_reconnected"] = True
        editor._lipsync_toggle.setChecked(False)   # noqa: SLF001
        _require(all(s.closed for s in streams), "a microphone stream was left open")
        report["mic_released"] = True


def _check_virtual_camera(editor, loop, report):
    frames, senders = [], set()
    ready, state = threading.Event(), {"fail": False}

    class Camera:
        def __init__(self, width, height, fps, fmt):
            self.width, self.height, self.fps = width, height, fps
            self.device = "Verification Camera"

        def send(self, frame):
            if state["fail"]:
                raise OSError("receiver went away")
            senders.add(threading.get_ident())
            ready.wait(30)                 # a receiver that is stuck on its first frame
            frames.append(frame)

        def close(self):
            pass

    output = editor._virtual_camera   # noqa: SLF001
    fake = _module("pyvirtualcam", Camera=Camera, PixelFormat=SimpleNamespace(RGB="RGB"))
    with _stub_modules(pyvirtualcam=fake):
        loop.longest = 0.0
        _require(output.set_enabled(True), "virtual camera did not start")
        _require(loop.run_until(lambda: output.stats()["dropped"] > 0, 20),
                 f"expected dropped frames with a slow receiver: {output.stats()}")
        ready.set()
        _require(loop.run_until(lambda: output.stats()["sent"] >= 5, 20),
                 f"frames did not flow after the receiver caught up: {output.stats()}")
        stats = output.stats()
        _require(threading.get_ident() not in senders,
                 "the GUI thread waited for a slow receiver")
        frame = frames[-1]
        magenta = (frame[..., 0] == 255) & (frame[..., 1] == 0) & (frame[..., 2] == 255)
        _require(0.05 < magenta.mean() < 0.98, "streamed frame does not show the puppet")
        report["virtual_camera"] = {
            "source_name": stats["source_name"], "size": [stats["width"], stats["height"]],
            "sent": stats["sent"], "dropped": stats["dropped"],
            "measured_fps": stats["measured_fps"], "gui_longest_gap_ms":
                round(loop.longest * 1000, 1), "alpha": stats["alpha"],
            "puppet_pixels": round(1 - float(magenta.mean()), 3)}
        state["fail"] = True
        _require(loop.run_until(lambda: not output.is_enabled(), 3),
                 "a failing receiver did not stop the output")
        _require(output.stats()["last_error"] == "receiver went away", "error not reported")
        report["virtual_camera"]["failure_reported"] = True


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class _Plugin:
    """A VTube Studio plug-in: a real WebSocket client of the local server."""

    def __init__(self, loop, port: int, origin: str | None = None):
        from PySide6.QtCore import QUrl
        from PySide6.QtNetwork import QNetworkRequest
        from PySide6.QtWebSockets import QWebSocket
        self.loop, self.sock, self.inbox = loop, QWebSocket(), []
        self.sock.textMessageReceived.connect(lambda text: self.inbox.append(json.loads(text)))
        request = QNetworkRequest(QUrl(f"ws://127.0.0.1:{port}"))
        if origin:
            request.setRawHeader(b"Origin", origin.encode())
        self.sock.open(request)

    def connected(self) -> bool:
        return self.sock.state().name == "ConnectedState"

    def ask(self, message_type: str, data: dict) -> dict:
        count = len(self.inbox)
        self.sock.sendTextMessage(json.dumps({
            "apiName": "VTubeStudioPublicAPI", "apiVersion": "1.0", "requestID": "v",
            "messageType": message_type, "data": data}))
        _require(self.loop.run_until(lambda: len(self.inbox) > count, 3),
                 f"no reply to {message_type}")
        return self.inbox[-1]

    def inject(self, param_id: str, value: float) -> dict:
        return self.ask("InjectParameterDataRequest",
                        {"parameterValues": [{"id": param_id, "value": value}]})

    def login(self, name: str) -> _Plugin:
        _require(self.loop.run_until(self.connected, 3), "native client could not connect")
        plugin = {"pluginName": name, "pluginDeveloper": "Verify"}
        token = self.ask("AuthenticationTokenRequest", plugin)["data"]["authenticationToken"]
        auth = self.ask("AuthenticationRequest", {"authenticationToken": token, **plugin})
        _require(auth["data"]["authenticated"], "authentication failed")
        return self


def _check_injection(canvas, first: _Plugin, second: _Plugin, param) -> None:
    """One plug-in drives a parameter; another is refused it meanwhile."""
    from rigora.puppet import vts_session as vs
    with _long_hold(canvas):
        reply = first.inject(param.id, param.max * 0.5)
        _require(reply["messageType"] == "InjectParameterDataResponse"
                 and math.isclose(canvas.parameter_values()[param.id], param.max * 0.5),
                 "injection did not reach the canvas")
        taken = second.inject(param.id, 0)
        _require(taken["data"].get("errorID") == vs.ERR_INJECT_PARAM_TAKEN,
                 "second plug-in was not refused a held parameter")


def _check_flood(loop, plugin: _Plugin, param) -> int:
    """Too many requests are refused without keeping the editor busy."""
    from rigora.puppet import vts_session as vs
    loop.longest_cpu = 0.0
    burst = int(vs.INJECT_BURST)
    for _ in range(burst + 40):
        plugin.sock.sendTextMessage(json.dumps({
            "messageType": "InjectParameterDataRequest",
            "data": {"parameterValues": [{"id": param.id, "value": 0.1}]}}))
    loop.run_until(lambda: len(plugin.inbox) > burst + 30, 5)
    limited = sum(1 for m in plugin.inbox if m["data"].get("errorID") == vs.ERR_RATE_LIMITED)
    _require(limited > 0, "flooding was not rate limited")
    _require(loop.longest_cpu < 0.5,
             f"VTS flood kept the GUI busy for {loop.longest_cpu:.3f}s at a time")
    return limited


def _check_vts(editor, loop, report):
    from rigora.puppet import vts_session as vs
    from rigora.puppet.vts_api import VTubeStudioServer
    canvas = editor.canvas()
    port = _free_port()
    server = VTubeStudioServer(canvas, port=port)
    _require(server.set_enabled(True), "VTS server did not listen")
    _require(server._server.serverAddress().toString() == "127.0.0.1",   # noqa: SLF001
             "VTS server is not bound to localhost")
    param = canvas.document().parameter("ParamAngleY")
    first, second = (_Plugin(loop, port).login(name) for name in ("Verify one", "Verify two"))
    _check_injection(canvas, first, second, param)
    limited = _check_flood(loop, first, param)
    revoked = server.revoke_tokens()
    after = first.inject(param.id, 0)
    _require(after["data"].get("errorID") == vs.ERR_REQUIRES_AUTHENTICATION,
             "revoked token still worked")
    web = _Plugin(loop, port, "https://example.invalid")
    loop.run_for(0.5)
    _require(not web.connected() and server.session_count() == 2, "a web origin got a session")
    for plugin in (first, second, web):
        plugin.sock.close()
    loop.run_for(0.2)
    server.set_enabled(False)
    report["vts_api"] = {"port_bound": "127.0.0.1", "inject": True, "param_taken_refused": True,
                         "rate_limited_replies": limited, "tokens_revoked": revoked,
                         "web_origin_refused": True,
                         "owner_after_disconnect": canvas.input_arbiter().owners().get(param.id)}


def check_live_workflow(window, root) -> dict:   # noqa: ARG001 - same hook signature
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    editor = window.editor
    loop = _Loop(app)
    report: dict = {}
    # Earlier checks may leave a motion preview playing; it would own parameters.
    editor._motion_dock.player().stop()   # noqa: SLF001
    loop.run_for(0.3)
    editor.canvas().input_arbiter().clear()
    try:
        _check_webcam(editor, loop, report)
        _check_mic(editor, loop, report)
        _check_virtual_camera(editor, loop, report)
        _check_vts(editor, loop, report)
        from rigora.puppet.input_sources_dialog import InputSourcesDialog
        from rigora.puppet.output_status_dialog import output_row
        sources = InputSourcesDialog(editor.canvas())          # built, never shown
        report["owner_rows"] = len(sources.rows())
        sources.deleteLater()
        report["status_rows"] = [output_row(r)[:2] for r in editor.output_report()]
        report["gui_longest_gap_ms"] = round(loop.longest * 1000, 1)
    finally:
        loop.stop()
    return report
