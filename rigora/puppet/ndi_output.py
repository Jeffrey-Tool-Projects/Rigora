"""Broadcast the puppet canvas as an NDI source.

NDI (Network Device Interface, NewTek) is the de-facto standard for
low-latency video routing between video-production tools (OBS,
vMix, Wirecast, …). When this output is on, any NDI receiver on the
same subnet sees the puppet as ``IMERVUE (Puppet)``.

Optional dep — ``ndi-python`` is the actively-maintained Python
binding. The wrapper lazy-imports it so the rest of the plugin stays
usable on machines without the NDI runtime.

Spout (Windows-only) and Syphon (macOS-only) intentionally not
covered here — their Python bindings are abandoned. Users who need
GPU-shared-texture-grade latency should pair the virtual camera with
OBS instead.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from rigora.puppet.live_service import (
    DEFAULT_FPS,
    FrameOutput,
    release_quietly,
    render_frame,
)
from rigora.puppet.output_pump import OutputStats
# Same size cap as the virtual camera (see ``MAX_OUTPUT_DIMENSION`` there). NDI
# itself doesn't reject huge frames, but a Cubism-native 3503×7777 source
# saturates a 1 Gbps LAN and chokes any downstream OBS receiver.
from rigora.puppet.virtual_camera import _scale_for_streaming

if TYPE_CHECKING:
    from rigora.puppet.canvas import PuppetCanvas

logger = logging.getLogger("rigora.puppet.ndi_output")

DEFAULT_SOURCE_NAME: str = "Imervue Puppet"


class NDIOutput(FrameOutput):
    """Stream the canvas as an NDI source.

    Lazy-imports ``NDIlib`` (the ndi-python module name) on
    :meth:`set_enabled(True)` so a missing NDI SDK doesn't break
    plugin load. When the SDK is missing, :meth:`set_enabled` returns
    ``False`` and the toggle reverts."""

    def __init__(
        self,
        canvas: PuppetCanvas,
        parent=None,
        *,
        fps: int = DEFAULT_FPS,
        source_name: str = DEFAULT_SOURCE_NAME,
    ):
        self._source_name = str(source_name)
        super().__init__(canvas, parent, fps=fps,
                         stats=OutputStats("ndi", source_name=self._source_name, alpha=True))
        self._ndi = None
        self._sender = None

    def source_name(self) -> str:
        return self._source_name

    def stats(self) -> dict:
        """What the output panel shows (R4.4), with the live receiver count."""
        if self._sender is not None and self._ndi is not None:
            count = getattr(self._ndi, "send_get_no_connections", None)
            if count is not None:
                try:
                    self._stats.receivers = int(count(self._sender, 0))
                except Exception:   # noqa: BLE001 - optional SDK call
                    self._stats.receivers = None
        return super().stats()

    def set_source_name(self, name: str) -> None:
        """Change the NDI source name that receivers see. Takes
        effect on the next enable — NDI sender names are baked at
        ``send_create`` time."""
        self._source_name = str(name) or DEFAULT_SOURCE_NAME

    # ---- start / stop --------------------------------------------------

    def _start(self) -> bool:
        document = self._canvas.document()
        if document is None:
            logger.info("NDI: no document — refusing to start")
            return False
        try:
            import NDIlib as ndi  # noqa: N813  # vendor lib name is PascalCase
        except ImportError:
            logger.info("ndi-python not installed; NDI output unavailable")
            return False
        try:
            if not ndi.initialize():
                return self._open_failed("NDI", RuntimeError("the NDI runtime did not start"))
        except Exception as exc:   # noqa: BLE001 - NDI surfaces vary
            return self._open_failed("NDI", exc)
        # From here on the runtime is up, so every failure has to shut it down.
        try:
            create = ndi.SendCreate()
            create.ndi_name = self._source_name
            sender = ndi.send_create(create)
            if sender is None:
                raise RuntimeError("the NDI source could not be created")
        except Exception as exc:   # noqa: BLE001 - NDI surfaces vary
            release_quietly("NDI destroy", ndi.destroy)
            return self._open_failed("NDI", exc)
        self._ndi = ndi
        self._sender = sender
        width, height = _scale_for_streaming(*document.size)
        self._begin(self._send_frame, OutputStats(
            "ndi", source_name=self._source_name, width=int(width), height=int(height),
            target_fps=float(self._fps), alpha=True))
        logger.info("NDI source %r is broadcasting at %d fps", self._source_name, self._fps)
        return True

    def _send_frame(self, frame) -> None:
        video_frame = self._ndi.VideoFrameV2()
        video_frame.data = frame
        video_frame.FourCC = self._ndi.FOURCC_VIDEO_TYPE_RGBA
        self._ndi.send_send_video_v2(self._sender, video_frame)

    def _stop(self) -> None:
        self._end()
        ndi, self._ndi = self._ndi, None
        sender, self._sender = self._sender, None
        if ndi is None:
            return
        if sender is not None:
            release_quietly("NDI send_destroy", lambda: ndi.send_destroy(sender))
        release_quietly("NDI destroy", ndi.destroy)

    # ---- frame pump ----------------------------------------------------

    def _on_tick(self) -> None:
        if self._sender is None or self._ndi is None or self._pump is None:
            return
        if self._pump.failed:
            self._stop_after_failure("NDI")
            return
        document = self._canvas.document()
        if document is None:
            return
        # Transparent background at document aspect: NDI carries RGBA, so
        # OBS / vMix can composite the puppet over their own scene without a
        # chroma-key pass.
        width, height = _scale_for_streaming(*document.size)
        image = render_frame(self._canvas, width, height, (0.0, 0.0, 0.0, 0.0))
        if image is None:
            return
        frame = _qimage_to_rgba_array(image, width, height)
        if frame is not None:
            self._pump.offer(frame)


def _qimage_to_rgba_array(image, target_width: int, target_height: int):
    """QImage → HxWx4 uint8 numpy scaled to ``(target_height,
    target_width)``. NDI expects RGBA frames — the alpha channel is
    preserved so receivers downstream can composite the puppet over
    their own backgrounds.

    Scaling happens here (rather than in ``_on_tick``) so a future
    fps / quality knob can swap the transformation mode without
    touching the rest of the pipeline."""
    import numpy as np
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage as _QImage
    if image.width() != target_width or image.height() != target_height:
        image = image.scaled(
            target_width, target_height,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    if image.format() != _QImage.Format.Format_RGBA8888:
        image = image.convertToFormat(_QImage.Format.Format_RGBA8888)
    width = image.width()
    height = image.height()
    if width <= 0 or height <= 0:
        return None
    ptr = image.constBits()
    if hasattr(ptr, "setsize"):
        ptr.setsize(image.sizeInBytes())
    arr = np.frombuffer(bytes(ptr), dtype=np.uint8).reshape((height, image.bytesPerLine()))
    return arr[:, : width * 4].reshape((height, width, 4)).copy()
