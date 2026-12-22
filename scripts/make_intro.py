"""Make Rigora's introduction film and pictures from the program itself (Windows).

    python scripts/make_intro.py --language en --output docs/assets

Every picture is drawn by Rigora: the character by its offline renderer, the editor by
grabbing real windows that are never shown on the desktop. Settings go to a temporary
folder. For each language the script writes ``intro<suffix>.mp4``, a short looping
``intro<suffix>.webp`` for pages that cannot play video, and ``intro-poster<suffix>.png``;
``--pictures`` writes the pictures without words, which all languages share.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

WIDTH, HEIGHT, FPS = 1280, 720, 30
FADE = 0.45
INK, TEAL, PAPER, SOFT, GOLD = "#19353c", "#176a6b", "#fbfcf9", "#e3ece7", "#cda35b"
#: Behind the separate parts: dark enough for the whites of the eyes.
TILE = "#a8c4be"
REPOSITORY = "github.com/Jeffrey-Tool-Projects/Rigora"
#: Part of the canvas (x0, y0, x1, y1) shown in close-ups of the face.
FACE = (332.0, 84.0, 692.0, 444.0)
#: The same, wide and tall enough to run off the bottom of the film.
BUST = (262.0, 84.0, 762.0, 494.0)

FACES: tuple[tuple[str, dict[str, float]], ...] = (
    ("neutral", {}),
    ("happy", {"ParamEyeLSmile": 1, "ParamEyeRSmile": 1, "ParamMouthForm": 1,
               "ParamMouthOpenY": 0.5, "ParamCheek": 0.7, "ParamAngleZ": 0.4}),
    ("surprised", {"ParamBrowLY": 1, "ParamBrowRY": 1, "ParamMouthOpenY": 0.85,
                   "ParamMouthForm": -0.2, "ParamAngleY": 0.3}),
    ("looking", {"ParamAngleX": 0.9, "ParamEyeBallX": 0.8, "ParamMouthForm": 0.6}),
    ("sad", {"ParamBrowLAngle": 1, "ParamBrowRAngle": 1, "ParamMouthForm": -1,
             "ParamEyeLOpen": 0.75, "ParamEyeROpen": 0.75, "ParamAngleY": -0.6}),
    ("wink", {"ParamEyeLOpen": 0, "ParamMouthForm": 1, "ParamMouthOpenY": 0.35,
              "ParamAngleZ": -0.6, "ParamCheek": 0.4}),
)


@dataclass(frozen=True)
class Piece:
    """One part of the character alone, and where it sits on the canvas."""
    image: object
    x: float
    y: float
    hidden: bool
    """Does not show while she rests: open hands and cheeks."""


@dataclass(frozen=True)
class Words:
    """What one language's film says."""
    suffix: str
    interface: str
    font: str
    title: str
    lead: str
    parts: str
    mesh: str
    slider: str
    faces: str
    timeline: str
    desktop: str
    closing: str
    features: str


LANGUAGES = {
    "en": Words("", "English", "Segoe UI", "Bring your characters to life",
                "Rig, animate and perform with 2D characters",
                "One character, 36 separate parts", "Every part is a mesh you can edit",
                "Move a slider and she turns her head", "Blinks, gaze and expressions",
                "Edit motions on a timeline", "Let her keep you company on the desktop",
                "Free and open source",
                "Webcam tracking  ·  Lip-sync  ·  Virtual camera  ·  GIF, MP4 and WebM"),
    "zh-tw": Words("-zh-tw", "Traditional_Chinese", "Microsoft JhengHei UI", "讓角色動起來",
                   "為 2D 角色製作骨架與動畫，並即時演出",
                   "一個角色，36 個獨立部件", "每個部件都是可以編輯的網格",
                   "拉動滑桿，她就會轉頭", "眨眼、視線與表情", "在時間軸上編輯動作",
                   "讓她在桌面上陪你", "免費、開放原始碼",
                   "攝影機追蹤  ·  對嘴  ·  虛擬攝影機  ·  GIF、MP4 與 WebM"),
    "zh-cn": Words("-zh-cn", "Chinese", "Microsoft YaHei UI", "让角色动起来",
                   "为 2D 角色制作骨架与动画，并实时演出",
                   "一个角色，36 个独立部件", "每个部件都是可以编辑的网格",
                   "拖动滑块，她就会转头", "眨眼、视线与表情", "在时间轴上编辑动作",
                   "让她在桌面上陪你", "免费、开放源代码",
                   "摄像头追踪  ·  口型同步  ·  虚拟摄像头  ·  GIF、MP4 与 WebM"),
}


def ease(t: float) -> float:
    """0 to 1 with a soft start and end."""
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def blend(a: dict[str, float], b: dict[str, float], t: float,
          rest: dict[str, float]) -> dict[str, float]:
    """The pose *t* of the way from *a* to *b*; missing parameters are at rest."""
    return {k: a.get(k, rest[k]) * (1 - t) + b.get(k, rest[k]) * t for k in {*a, *b}}


def hide_windows(app):
    """Keep every window off the desktop and away from the keyboard focus."""
    from PySide6.QtCore import QEvent, QObject, Qt
    from PySide6.QtWidgets import QWidget

    class Hidden(QObject):
        def eventFilter(self, target, event):   # noqa: N802 - Qt name
            if (event.type() == QEvent.Type.Polish and isinstance(target, QWidget)
                    and target.isWindow()):
                target.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
                target.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            return False

    guard = Hidden(app)
    app.installEventFilter(guard)
    return guard


def pump(milliseconds: int) -> None:
    """Let Qt work for a while."""
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


class Actor:
    """The bundled character, drawn by the offline renderer."""

    def __init__(self, scale: float = 1.5) -> None:
        from rigora.puppet.document_io import load_puppet
        from rigora.puppet.offline_render_gl import CanvasRenderer
        from rigora.puppet.runtime import default_parameter_values
        from rigora.system.app_paths import examples_dir
        self.document = load_puppet(examples_dir() / "puppet" / "imeru.puppet")
        self.rest = default_parameter_values(self.document)
        self.scale = scale
        width, height = (round(v * scale) for v in self.document.size)
        self._renderer = CanvasRenderer(self.document, width, height, (0.0, 0.0, 0.0, 0.0))
        self._sources: dict[tuple[str, str], object] = {}

    def picture(self, values: dict[str, float]):
        """The character in a pose, as a transparent image."""
        return to_image(self._renderer({**self.rest, **values}))

    def motion(self, name: str, t: float, use: str = ""):
        """The motion *name* at *t* seconds, with physics; ask for the frames in order."""
        from rigora.puppet.offline_export import FrameSource
        key = (name, use)
        if key not in self._sources:
            self._sources[key] = FrameSource(self.document, motion=name)
        source = self._sources[key]
        return self.picture(source.values(min(t, source.duration), 0.5))

    def parts(self) -> list[Piece]:
        """Every part alone, back to front."""
        from rigora.puppet.runtime import resolve_drawable_opacity
        out = []
        for drawable in sorted(self.document.drawables, key=lambda d: d.draw_order):
            if drawable.id.startswith(("hit_", "smile_")):
                continue        # click areas, and a second use of the lash pictures
            alone = deepcopy(self.document)
            alone.drawables = [replace(drawable, opacity=1.0, opacity_keys=None)]
            self._renderer.canvas.load_document(alone)
            pixels = self._renderer(self.rest)
            ys, xs = np.nonzero(pixels[..., 3] > 4)
            x0, y0 = xs.min(), ys.min()
            crop = pixels[y0:ys.max() + 1, x0:xs.max() + 1].copy()
            out.append(Piece(to_image(crop), x0 / self.scale, y0 / self.scale,
                             resolve_drawable_opacity(drawable, self.rest) <= 0.0))
        self._renderer.canvas.load_document(self.document)
        return out


def to_image(pixels: np.ndarray):
    """A Qt image that owns a copy of straight-alpha RGBA *pixels*."""
    from PySide6.QtGui import QImage
    height, width = pixels.shape[:2]
    data = np.ascontiguousarray(pixels)
    image = QImage(data.data, width, height, 4 * width, QImage.Format.Format_RGBA8888)
    return image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied).copy()


class Editor:
    """A real, hidden editor window showing the character."""

    SIZE = (1180, 600)

    def __init__(self, words: Words) -> None:
        from rigora.editor_window import EditorWindow
        from rigora.i18n.language_wrapper import language_wrapper
        from rigora.system.app_paths import examples_dir
        language_wrapper.reset_language(words.interface)
        self.window = EditorWindow()
        self.window.resize(*self.SIZE)
        self.window.show()
        self.workspace = self.window.editor
        if not self.workspace.open_puppet(str(examples_dir() / "puppet" / "imeru.puppet")):
            raise RuntimeError("the editor could not open the bundled character")
        self.canvas = self.workspace.canvas()
        self.sliders = self.workspace._parameter_dock   # noqa: SLF001
        self.workspace._motion_dock.hide()   # noqa: SLF001 - leaves the room to the canvas
        pump(1200)
        self._look_at((512.0, 330.0), 2.6)
        self.timeline = self._timeline()

    def _look_at(self, point: tuple[float, float], closer: float) -> None:
        """Bring *point* of the character to the middle, *closer* than the whole of her."""
        self.canvas.reset_view()
        pump(200)
        x, y = self.canvas.width() / 2, self.canvas.height() / 2
        fit = min(self.canvas.width() / self.canvas.document().size[0],
                  self.canvas.height() / self.canvas.document().size[1])
        self.canvas._user_view_locked = True   # noqa: SLF001 - as after the mouse wheel
        zoom = fit * closer
        self.canvas._zoom = zoom   # noqa: SLF001
        self.canvas._pan_x = x - point[0] * zoom   # noqa: SLF001
        self.canvas._pan_y = y - point[1] * zoom   # noqa: SLF001
        self.canvas.update()

    def _timeline(self):
        from rigora.puppet.motion_timeline import MotionTimelineDialog
        document = self.canvas.document()
        motion = next(m for m in document.motions if m.name == "wave")
        dialog = MotionTimelineDialog(motion, self.window,
                                      ranges={p.id: (p.min, p.max) for p in document.parameters})
        dialog.resize(880, 470)
        dialog.show()
        dialog.select_track("ParamArmRB")
        pump(400)
        return dialog

    def grab(self):
        """The window as it looks now, OpenGL canvas included."""
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QPainter
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()
        picture = self.window.grab()
        painter = QPainter(picture)
        painter.drawImage(self.canvas.mapTo(self.window, QPoint(0, 0)),
                          self.canvas.grabFramebuffer())
        painter.end()
        return picture.toImage()

    def set_slider(self, parameter: str, value: float) -> None:
        """Move a slider of the parameter panel, which moves the character."""
        slider = self.sliders.slider_for(parameter)
        span = next(p for p in self.canvas.document().parameters if p.id == parameter)
        share = (value - span.min) / (span.max - span.min)
        slider.setValue(round(slider.minimum() + share * (slider.maximum() - slider.minimum())))

    def set_mesh(self, part: str | None) -> None:
        """Edit the mesh of *part* with all its points selected, or stop editing."""
        self.canvas.set_mesh_edit_enabled(part is not None)
        if part is None:
            self.canvas.set_vertex_selection(None)
        else:
            self.canvas.select_all_vertices(part)
        self.canvas.update()


class Film:
    """The scenes; each one paints itself at a time counted from its own start."""

    def __init__(self, actor: Actor, editor: Editor, words: Words,
                 pieces: list[Piece]) -> None:
        self.actor, self.editor, self.words, self.pieces = actor, editor, words, pieces
        self.cells = sheet_cells(self.pieces)
        self.scenes: tuple[tuple[float, Callable], ...] = (
            (4.0, self.opening), (6.5, self.separate), (3.5, self.mesh), (6.0, self.turn),
            (6.5, self.faces), (5.0, self.timeline), (5.0, self.desktop), (4.0, self.closing))

    @property
    def duration(self) -> float:
        """Length in seconds; neighbouring scenes overlap while they fade."""
        return sum(length for length, _ in self.scenes) - FADE * (len(self.scenes) - 1)

    def frame(self, t: float):
        """The picture at *t* seconds."""
        from PySide6.QtGui import QImage, QPainter
        out = QImage(WIDTH, HEIGHT, QImage.Format.Format_RGB32)
        painter = QPainter(out)
        start = 0.0
        for index, (length, scene) in enumerate(self.scenes):
            local = t - start
            if 0.0 <= local < length + 1e-6:
                painter.setOpacity(1.0 if index == 0 else ease(local / FADE))
                painter.drawImage(0, 0, self._still(scene, local))
            start += length - FADE
        painter.end()
        return out

    def _still(self, scene: Callable, t: float):
        from PySide6.QtGui import QImage, QPainter
        image = QImage(WIDTH, HEIGHT, QImage.Format.Format_ARGB32_Premultiplied)
        painter = QPainter(image)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform
                               | QPainter.RenderHint.TextAntialiasing)
        backdrop(painter)
        scene(painter, t)
        painter.end()
        return image

    # ---- helpers ----------------------------------------------------------------------------
    def write(self, painter, text: str, box: tuple[float, float, float, float],
              size: int, **look) -> None:
        """Draw *text* in *box*; ``colour``, ``bold`` and ``centre`` change its look."""
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QFont
        font = QFont(self.words.font)
        font.setPixelSize(size)
        font.setWeight(QFont.Weight.DemiBold if look.get("bold") else QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(look.get("colour", INK)))
        side = Qt.AlignmentFlag.AlignHCenter if look.get("centre") else Qt.AlignmentFlag.AlignLeft
        painter.drawText(QRectF(*box), side | Qt.AlignmentFlag.AlignVCenter
                         | Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextDontClip, text)

    def caption(self, painter, text: str, t: float) -> None:
        """The line above a scene, sliding in."""
        shift = 18.0 * (1.0 - ease(t / 0.6))
        self.write(painter, text, (60 + shift, 22, WIDTH - 120, 60), 34, bold=True)

    def figure(self, painter, image, box: tuple[float, float, float], source=None) -> None:
        """Draw a character picture at x, y with a height, whole or its *source* part."""
        from PySide6.QtCore import QRectF
        scale = self.actor.scale
        x0, y0, x1, y1 = source or (0.0, 0.0, *self.actor.document.size)
        x, y, height = box
        width = height * (x1 - x0) / (y1 - y0)
        painter.drawImage(QRectF(x, y, width, height), image,
                          QRectF(x0 * scale, y0 * scale, (x1 - x0) * scale, (y1 - y0) * scale))

    # ---- scenes -----------------------------------------------------------------------------
    def opening(self, painter, t: float) -> None:
        """The name, and the character waving."""
        self.figure(painter, self.actor.motion("wave", t * 0.8), (640, -70, 1010))
        rise = 24.0 * (1.0 - ease(t / 0.9))
        painter.setOpacity(ease(t / 0.7))
        self.write(painter, "Rigora", (80, 190 + rise, 640, 120), 104, bold=True, colour=TEAL)
        self.write(painter, self.words.title, (86, 318 + rise, 600, 60), 40, bold=True)
        painter.setOpacity(ease((t - 0.4) / 0.7))
        self.write(painter, self.words.lead, (88, 384 + rise, 560, 70), 24, colour="#52686e")

    def separate(self, painter, t: float) -> None:
        """The character comes apart into her parts and back together."""
        self.caption(painter, self.words.parts, t)
        out = ease((t - 0.7) / 1.7) * (1.0 - ease((t - 4.6) / 1.4))
        draw_parts(painter, self.pieces, self.cells, out)

    def mesh(self, painter, t: float) -> None:
        """The points of one part after another, in the editor."""
        shown = ("face", "bangs", "jacket", "body")
        self.editor.set_mesh(shown[min(3, int((t - 0.5) / 0.75))] if t > 0.5 else None)
        self.caption(painter, self.words.mesh, t)
        self._window(painter, self.editor.grab())

    def turn(self, painter, t: float) -> None:
        """Sliders move and the character follows."""
        self.editor.set_mesh(None)
        swing = math.sin(max(0.0, t - 0.5) * 1.9) * ease(t - 0.3)
        self.editor.set_slider("ParamAngleX", swing)
        self.editor.set_slider("ParamAngleY", 0.7 * math.sin(max(0.0, t - 0.5) * 1.1))
        self.editor.set_slider("ParamAngleZ", -0.6 * swing)
        self.editor.set_slider("ParamBodyAngleX", 0.7 * swing)
        self.caption(painter, self.words.slider, t)
        self._window(painter, self.editor.grab())

    def _window(self, painter, image) -> None:
        framed(painter, image, ((WIDTH - image.width()) / 2, 96))

    def faces(self, painter, t: float) -> None:
        """One face after another, with the row of them below."""
        step = 1.0
        index = min(len(FACES) - 1, int(t / step))
        after = min(len(FACES) - 1, index + 1)
        share = ease((t - index * step - 0.62) / 0.36)
        pose = blend(FACES[index][1], FACES[after][1], share, self.actor.rest)
        self.caption(painter, self.words.faces, t)
        self.figure(painter, self.actor.picture(pose), (253, 92, 636), BUST)

    def timeline(self, painter, t: float) -> None:
        """The curve editor beside the motion it holds."""
        self.caption(painter, self.words.timeline, t)
        framed(painter, self.editor.timeline.grab().toImage(), (44, 150))
        self.figure(painter, self.actor.motion("wave", t * 0.75, "timeline"), (886, 70, 640))

    def desktop(self, painter, t: float) -> None:
        """The character standing on a plain desktop."""
        desk(painter)
        self.caption(painter, self.words.desktop, t)
        self.figure(painter, self.actor.motion("idle_look", t + 0.5), (760, 108, 566))
        self.figure(painter, self.actor.motion("greet", max(0.0, t - 0.8)), (190, 268, 404))

    def closing(self, painter, t: float) -> None:
        """Where to find the program."""
        self.figure(painter, self.actor.motion("greet", max(0.0, t - 0.2), "end"),
                    (840, 30, 740))
        painter.setOpacity(ease(t / 0.6))
        self.write(painter, "Rigora", (80, 200, 640, 90), 76, bold=True, colour=TEAL)
        self.write(painter, self.words.closing, (84, 296, 640, 56), 34, bold=True)
        self.write(painter, REPOSITORY, (84, 356, 760, 44), 24, colour=TEAL)
        self.write(painter, self.words.features, (84, 420, 760, 70), 20, colour="#52686e")


# ---- drawing --------------------------------------------------------------------------------
def backdrop(painter) -> None:
    """Paper with a thin orbit behind everything."""
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QColor, QLinearGradient, QPen
    ramp = QLinearGradient(QPointF(0, 0), QPointF(WIDTH, HEIGHT))
    ramp.setColorAt(0.0, QColor(PAPER))
    ramp.setColorAt(1.0, QColor(SOFT))
    painter.fillRect(QRectF(0, 0, WIDTH, HEIGHT), ramp)
    ring = QColor(GOLD)
    ring.setAlphaF(0.35)
    painter.setPen(QPen(ring, 2.0))
    painter.drawEllipse(QPointF(990, 360), 330, 330)
    painter.drawEllipse(QPointF(990, 360), 352, 352)


def desk(painter) -> None:
    """A made-up desktop: a plain wallpaper and a task bar."""
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QColor, QLinearGradient
    sky = QLinearGradient(QPointF(0, 0), QPointF(0, HEIGHT))
    sky.setColorAt(0.0, QColor("#dbe9e6"))
    sky.setColorAt(1.0, QColor("#9fc4bf"))
    painter.fillRect(QRectF(0, 0, WIDTH, HEIGHT), sky)
    painter.fillRect(QRectF(0, HEIGHT - 48, WIDTH, 48), QColor("#f1f5f3"))
    for k, colour in enumerate((TEAL, GOLD, "#7f9ea0", "#d0683f")):
        painter.fillRect(QRectF(WIDTH / 2 - 84 + 46 * k, HEIGHT - 36, 24, 24), QColor(colour))


def framed(painter, image, corner: tuple[float, float]) -> None:
    """A window picture with a soft shadow."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor
    x, y = corner
    painter.setPen(Qt.PenStyle.NoPen)
    for k in range(10, 0, -1):
        painter.setBrush(QColor(20, 40, 46, 7))
        painter.drawRoundedRect(QRectF(x - k, y - k + 5, image.width() + 2 * k,
                                       image.height() + 2 * k), 8 + k, 8 + k)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawImage(QPointF(x, y), image)


COLUMNS, CELL = 9, (138.0, 148.0)
#: Height and corner of the whole character while she comes apart, on the frame.
STAND = (616.0, 450.0, 90.0)


def sheet_cells(pieces: list[Piece]) -> list[tuple[float, float, float]]:
    """Where each part goes on the sheet: middle x, middle y and scale."""
    cells = []
    for index, piece in enumerate(pieces):
        column, row = index % COLUMNS, index // COLUMNS
        fit = min((CELL[0] - 22) / piece.image.width(), (CELL[1] - 20) / piece.image.height(), 1.3)
        cells.append((20 + CELL[0] * (column + 0.5), 100 + CELL[1] * (row + 0.5), fit))
    return cells


def draw_parts(painter, pieces: list[Piece], cells: list, out: float) -> None:
    """The parts *out* of the way from the assembled character (0) to the sheet (1)."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(TILE))
    painter.setOpacity(ease(out * 2.0))
    for cx, cy, _fit in cells:
        painter.drawRoundedRect(QRectF(cx - CELL[0] / 2 + 3, cy - CELL[1] / 2 + 3,
                                       CELL[0] - 6, CELL[1] - 6), 8, 8)
    painter.setOpacity(1.0)
    height, left, top = STAND
    zoom = height / 1664.0
    for index, (piece, cell) in enumerate(zip(pieces, cells, strict=True)):
        share = ease((out - 0.35 * index / len(pieces)) / 0.65)
        if piece.hidden and share <= 0.0:
            continue
        image, scale = piece.image, zoom / 1.5
        whole = (left + piece.x * zoom + image.width() * scale / 2,
                 top + piece.y * zoom + image.height() * scale / 2, scale)
        mx, my, size = (a + (b - a) * share for a, b in zip(whole, cell, strict=True))
        width, tall = image.width() * size, image.height() * size
        painter.setOpacity(share if piece.hidden else 1.0)
        painter.drawImage(QRectF(mx - width / 2, my - tall / 2, width, tall), image)
    painter.setOpacity(1.0)


# ---- output ---------------------------------------------------------------------------------
def rgb(image) -> np.ndarray:
    """The pixels of a Qt image as H x W x 3."""
    from PySide6.QtGui import QImage
    image = image.convertToFormat(QImage.Format.Format_RGB888)
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), -1)
    return rows[:, :image.width() * 3].reshape(image.height(), image.width(), 3).copy()


def write_film(film: Film, output: Path, suffix: str) -> dict:
    """Encode the film, its poster and the short loop."""
    import imageio.v2 as imageio
    from PIL import Image
    path = output / f"intro{suffix}.mp4"
    loop = []
    total = round(film.duration * FPS)
    with imageio.get_writer(path, fps=FPS, codec="libx264", macro_block_size=8,
                            output_params=["-crf", "23", "-preset", "slow",
                                           "-movflags", "+faststart"]) as writer:
        for number in range(total):
            pixels = rgb(film.frame(number / FPS))
            writer.append_data(pixels)
            if number == round(1.9 * FPS):
                Image.fromarray(pixels).save(output / f"intro-poster{suffix}.png", optimize=True)
            if number % 3 == 0 and number / FPS < 24.0:
                loop.append(Image.fromarray(pixels).resize((640, 360), Image.Resampling.LANCZOS))
    loop[0].save(output / f"intro{suffix}.webp", save_all=True, append_images=loop[1:],
                 duration=round(3000 / FPS), loop=0, quality=62, method=4)
    return {"frames": total, "seconds": round(film.duration, 2),
            "bytes": {p.name: p.stat().st_size for p in output.glob(f"intro*{suffix}.*")}}


def write_pictures(actor: Actor, pieces: list[Piece], output: Path) -> list[str]:
    """The pictures without words: her parts, and her faces."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage, QPainter
    sheet = QImage(WIDTH, 608, QImage.Format.Format_RGB32)
    sheet.fill(QColor(PAPER))
    painter = QPainter(sheet)
    painter.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform
                           | QPainter.RenderHint.Antialiasing)
    painter.translate(0, -92)
    draw_parts(painter, pieces, sheet_cells(pieces), 1.0)
    painter.end()
    sheet.save(str(output / "imeru-parts.png"))
    row = QImage(1260, 840, QImage.Format.Format_RGB32)
    row.fill(QColor(PAPER))
    painter = QPainter(row)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    x0, y0, x1, y1 = (v * actor.scale for v in FACE)
    for index, (_name, pose) in enumerate(FACES):
        painter.fillRect(QRectF(index % 3 * 420 + 6, index // 3 * 420 + 6, 408, 408),
                         QColor(SOFT))
        painter.drawImage(QRectF(index % 3 * 420 + 6, index // 3 * 420 + 6, 408, 408),
                          actor.picture(pose), QRectF(x0, y0, x1 - x0, y1 - y0))
    painter.end()
    row.save(str(output / "imeru-expressions.png"))
    return ["imeru-parts.png", "imeru-expressions.png"]


def main(argv: list[str] | None = None) -> None:
    """Run from the command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--language", choices=LANGUAGES)
    parser.add_argument("--pictures", action="store_true")
    parser.add_argument("--stills", action="store_true",
                        help="write one picture per second instead of the film")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    with tempfile.TemporaryDirectory(prefix="rigora-intro-",
                                     ignore_cleanup_errors=True) as folder:
        os.environ["RIGORA_DATA_DIR"] = folder
        os.environ["RIGORA_SETTINGS_PATH"] = str(Path(folder) / "settings.json")
        report = make(args)
    print(json.dumps(report, indent=2))
    sys.stdout.flush()
    os._exit(0)     # the hidden OpenGL windows go with the process


def make(args: argparse.Namespace) -> dict:
    """Draw what the command line asks for and report what was written."""
    from PySide6.QtWidgets import QApplication
    app = QApplication([])
    app.setProperty("guard", hide_windows(app))
    report: dict = {}
    actor = Actor()
    pieces = actor.parts()
    if args.pictures:
        report["pictures"] = write_pictures(actor, pieces, args.output)
    if args.language:
        words = LANGUAGES[args.language]
        film = Film(actor, Editor(words), words, pieces)
        if args.stills:
            for second in range(int(film.duration) + 1):
                film.frame(float(second)).save(str(args.output / f"still_{second:02d}.png"))
        else:
            report["film"] = write_film(film, args.output, words.suffix)
    return report


if __name__ == "__main__":
    main()
