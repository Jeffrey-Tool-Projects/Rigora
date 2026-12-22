"""Start, stop and frame pacing shared by the live outputs.

:class:`ToggledService` is anything one toolbar toggle switches on and off
(the virtual camera, NDI, the VTS API server). :class:`FrameOutput` adds what
the two video outputs have in common: a render timer on the GUI thread, a
:class:`~rigora.puppet.output_pump.FramePump` that sends on a worker, and
stopping by itself once the receiver keeps failing.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

from OpenGL.error import GLError
from PySide6.QtCore import QObject, QTimer, Signal

from rigora.puppet.output_pump import FramePump, OutputStats

if TYPE_CHECKING:
    from PySide6.QtGui import QImage

    from rigora.puppet.canvas import PuppetCanvas

logger = logging.getLogger("rigora.puppet.live_service")

DEFAULT_FPS: int = 30


class ToggledService(QObject):
    """A service that is off until :meth:`set_enabled` starts it."""

    state_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._enabled = False

    def is_enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> bool:
        """Start or stop; ``False`` when a start failed and the service is off."""
        if enabled == self._enabled:
            return True
        started = self._start() if enabled else True
        if not enabled:
            self._stop()
        self._enabled = bool(enabled) and started
        self.state_changed.emit()
        return started

    def shutdown(self) -> None:
        """Stop for good, without announcing it."""
        self._stop()
        self._enabled = False

    def _start(self) -> bool:
        raise NotImplementedError

    def _stop(self) -> None:
        raise NotImplementedError


class FrameOutput(ToggledService):
    """Renders the canvas on a timer and hands the frames to a worker.

    Subclasses open their receiver in ``_start`` and call :meth:`_begin`,
    release it in ``_stop`` after :meth:`_end`, and convert one frame per
    ``_on_tick``.
    """

    def __init__(self, canvas: PuppetCanvas, parent=None, *, fps: int = DEFAULT_FPS,
                 stats: OutputStats) -> None:
        super().__init__(parent)
        self._canvas = canvas
        self._fps = max(1, int(fps))
        self._pump: FramePump | None = None
        self._stats = stats
        self._stats.target_fps = float(self._fps)
        self._timer = QTimer(self)
        self._timer.setInterval(int(1000 / self._fps))
        self._timer.timeout.connect(self._on_tick)

    def fps(self) -> int:
        return self._fps

    def set_fps(self, fps: int) -> None:
        """Change the target frame rate. The receiver learns the rate when it
        is opened, so it takes full effect on the next enable."""
        self._fps = max(1, int(fps))
        self._timer.setInterval(int(1000 / self._fps))

    def stats(self) -> dict:
        """What the output panel shows (R4.4)."""
        return self._stats.to_dict()

    def _open_failed(self, name: str, exc: Exception) -> bool:
        """Record why the receiver could not be opened; always ``False``."""
        logger.warning("%s open failed: %s", name, exc)
        self._stats.last_error = str(exc) or type(exc).__name__
        self._stats.connected = False
        return False

    def _begin(self, send: Callable[[object], None], stats: OutputStats) -> None:
        """Start pacing. Sending runs on a worker with a two-frame queue: a slow
        receiver drops frames instead of stalling the editor's GUI thread."""
        self._stats = stats
        self._pump = FramePump(send, stats)
        self._timer.start()

    def _end(self) -> None:
        """Stop pacing and wait for the worker, so the receiver can be closed."""
        self._timer.stop()
        pump, self._pump = self._pump, None
        if pump is not None:
            pump.close()

    def _stop_after_failure(self, name: str) -> None:
        """Switch off because the receiver kept refusing frames."""
        logger.warning("%s send failed: %s", name, self._stats.last_error)
        self._stop()
        self._enabled = False
        self.state_changed.emit()

    def _on_tick(self) -> None:
        raise NotImplementedError


def render_frame(canvas: PuppetCanvas, width: int, height: int,
                 background_rgba: tuple[float, float, float, float]) -> QImage | None:
    """The puppet alone (no backdrop, no overlay) at ``width`` x ``height``, or
    ``None`` to skip this frame: no GL context yet, or the canvas is gone."""
    try:
        return canvas.render_offscreen_puppet(width, height, background_rgba=background_rgba)
    except (GLError, RuntimeError):
        return None


def release_quietly(what: str, release: Callable[[], object]) -> None:
    """Run a third-party release call; a failing one must not stop the others."""
    try:
        release()
    except Exception as exc:   # noqa: BLE001 - vendor close paths raise anything
        logger.warning("%s failed: %s", what, exc)
