"""Start, stop, failure and release rules shared by the live outputs (stand-in receivers)."""
from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from rigora.puppet.live_service import ToggledService
from rigora.puppet.ndi_output import NDIOutput
from rigora.puppet.virtual_camera import VirtualCameraOutput

CANVAS = SimpleNamespace(document=lambda: SimpleNamespace(size=(64, 48)),
                         render_offscreen_puppet=lambda *_a, **_k: None)


class _Service(ToggledService):
    def __init__(self, starts=True):
        super().__init__()
        self.starts, self.calls = starts, []

    def _start(self):
        self.calls.append("start")
        return self.starts

    def _stop(self):
        self.calls.append("stop")


def test_a_service_starts_and_stops_once_and_announces_each_change(qapp):
    service, changes = _Service(), []
    service.state_changed.connect(lambda: changes.append(service.is_enabled()))
    assert service.set_enabled(False)
    assert service.calls == []
    assert service.set_enabled(True)
    assert service.set_enabled(True)
    assert service.set_enabled(False)
    assert service.calls == ["start", "stop"]
    assert changes == [True, False]
    service.set_enabled(True)
    service.shutdown()
    assert not service.is_enabled()
    assert changes == [True, False, True]


def test_a_failed_start_leaves_the_service_off(qapp):
    service, changes = _Service(starts=False), []
    service.state_changed.connect(lambda: changes.append(service.is_enabled()))
    assert service.set_enabled(True) is False
    assert not service.is_enabled()
    assert changes == [False]


def _ndi(calls, **overrides):
    def record(name, result=True):
        return lambda *_a: (calls.append(name), result)[1]

    api = {"initialize": record("initialize"), "destroy": record("destroy"),
           "SendCreate": SimpleNamespace, "send_create": record("send_create", object()),
           "send_destroy": record("send_destroy"), "VideoFrameV2": SimpleNamespace,
           "FOURCC_VIDEO_TYPE_RGBA": 1, "send_send_video_v2": record("send"),
           "send_get_no_connections": lambda *_a: 2}
    return SimpleNamespace(**{**api, **overrides})


def _raise(message):
    def fail(*_args, **_kwargs):
        raise OSError(message)
    return fail


@pytest.mark.parametrize("send_create, reason", [
    (_raise("no network"), "no network"),
    (lambda *_a: None, "the NDI source could not be created"),
])
def test_ndi_shuts_the_runtime_down_when_the_source_cannot_open(
        qapp, monkeypatch, send_create, reason):
    calls = []
    monkeypatch.setitem(sys.modules, "NDIlib", _ndi(calls, send_create=send_create))
    output = NDIOutput(CANVAS)
    assert output.set_enabled(True) is False
    assert calls == ["initialize", "destroy"]
    assert output.stats()["last_error"] == reason
    assert not output.stats()["connected"]


def test_ndi_releases_everything_even_when_one_release_fails(qapp, monkeypatch):
    calls = []
    monkeypatch.setitem(sys.modules, "NDIlib", _ndi(calls, send_destroy=_raise("gone")))
    output = NDIOutput(CANVAS, source_name="Stage")
    assert output.set_enabled(True)
    stats = output.stats()
    assert (stats["source_name"], stats["receivers"], stats["alpha"]) == ("Stage", 2, True)
    output.shutdown()
    assert calls[-1] == "destroy"
    assert not output.is_enabled()


def test_an_output_whose_receiver_keeps_failing_switches_itself_off(
        qapp, monkeypatch, pump_until):
    closed = []
    camera = SimpleNamespace(width=64, height=48, device="Fake", send=_raise("receiver closed"),
                             close=lambda: closed.append(True))
    monkeypatch.setitem(sys.modules, "pyvirtualcam", SimpleNamespace(
        Camera=lambda **_kw: camera, PixelFormat=SimpleNamespace(RGB=0)))
    output, changes = VirtualCameraOutput(CANVAS), []
    output.state_changed.connect(lambda: changes.append(output.is_enabled()))
    assert output.set_enabled(True)
    pump = output._pump   # noqa: SLF001
    assert pump_until(lambda: pump.failed or not pump.offer(object()) and pump.failed)
    output._on_tick()   # noqa: SLF001
    assert closed == [True]
    assert changes == [True, False]
    assert output.stats()["last_error"] == "receiver closed"


def test_a_busy_vts_port_leaves_no_server_behind(qapp):
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtNetwork import QHostAddress, QTcpServer

    sockets = pytest.importorskip("PySide6.QtWebSockets")
    from rigora.puppet.vts_api import VTubeStudioServer
    blocker = QTcpServer()
    assert blocker.listen(QHostAddress("127.0.0.1"), 0)
    server = VTubeStudioServer(CANVAS, port=blocker.serverPort())
    try:
        assert [server.set_enabled(True) for _ in range(3)] == [False] * 3
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert server.findChildren(sockets.QWebSocketServer) == []
    finally:
        blocker.close()


def test_vts_answers_endlessly_nested_json_with_an_error(qapp):
    from rigora.puppet.vts_api import VTubeStudioHandler, VTubeStudioServer
    sent = []
    socket = SimpleNamespace(sendTextMessage=sent.append)
    server = VTubeStudioServer(CANVAS)
    server._sessions = _ById(socket, VTubeStudioHandler(CANVAS))   # noqa: SLF001
    server._on_text(socket, "[" * 200_000)   # noqa: SLF001
    assert len(sent) == 1
    assert "not valid JSON" in sent[0]


class _ById:
    """A session map for an unhashable stand-in socket."""

    def __init__(self, key, value):
        self._key, self._value = key, value

    def get(self, key):
        return self._value if key is self._key else None
