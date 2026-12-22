"""One place that knows how to open an animation encoder.

The offline export and the live recorder both write GIF, MP4 and WebM through
imageio; the codec, GIF timing and sound rules live here so they cannot drift
apart.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

VIDEO_EXTENSIONS = (".gif", ".mp4", ".webm")


def gif_delays(fps: float, frames: int) -> list[int]:
    """Milliseconds per frame. GIF stores hundredths of a second, so the rounding
    is spread over the frames and the clip keeps its length."""
    ends = [round(index * 100 / fps) for index in range(frames + 1)]
    return [(end - begin) * 10 for begin, end in zip(ends, ends[1:], strict=False)]


def open_writer(path: Path, fps: float, *, frames: int | None = None,
                audio: str | None = None) -> Any:
    """An imageio writer for ``path``, chosen by its extension.

    ``frames`` is the planned frame count when it is known. ``audio`` is muxed
    into a video: a longer sound is cut at the last frame and a shorter one is
    padded with silence, so the sound never changes the number of frames.
    """
    # Through the package itself: applications that embed the editor replace
    # imageio.get_writer in their tests.
    import imageio
    suffix = path.suffix.lower()
    webm = suffix == ".webm"
    if suffix == ".gif":
        delays = gif_delays(fps, frames) if frames else 1000 / fps
        return imageio.get_writer(str(path), duration=delays, loop=0)
    options: dict[str, Any] = {"fps": fps}
    if webm:
        options["codec"] = "libvpx-vp9"       # the container rejects the default H.264
    if audio is not None:
        options.update(audio_path=audio, output_params=["-af", "apad", "-shortest"],
                       audio_codec="libopus" if webm else "aac")
    return imageio.get_writer(str(path), **options)
