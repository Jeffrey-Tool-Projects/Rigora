"""Window-placement helpers for the desktop-pet overlay.

Edge-snap, multi-monitor position restore, default-corner parking and
the Qt-screen snapshotting these need. Pulled out of
:class:`~rigora.desktop_pet.pet_window.PetWindow` so the window does
not also own all the geometry maths; the pure decision logic already
lives in :mod:`rigora.desktop_pet.edge_snap` and these functions are
the thin Qt-geometry glue that feeds it.

Each function takes the ``window`` it operates on rather than being a
method, keeping the window class focused on lifecycle / coordination.
The Qt-geometry calls can't run headless, so the glue is excluded from
coverage; the decision logic it delegates to is unit-tested in
``test_desktop_pet_edge_snap``.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication

from rigora.desktop_pet import pet_screens
from rigora.desktop_pet.edge_snap import (
    Rect,
    ScreenInfo,
    clamp_window_to_screen,
    resolve_screen,
    snap_to_screen_edges,
)

if TYPE_CHECKING:
    from rigora.desktop_pet.pet_window import PetWindow

DEFAULT_CORNER_MARGIN = 16
"""Inset (px) from the screen's bottom-right when parking a fresh pet."""

DEFAULT_POSITION = [-1, -1]
"""Sentinel persisted position meaning "use the default corner"."""

POSITION_PAIR_LEN = 2


def screen_info(screen) -> ScreenInfo:   # pragma: no cover - Qt geometry
    """Snapshot a Qt :class:`QScreen` into a pure :class:`ScreenInfo`.

    Uses ``availableGeometry`` (excludes taskbar / menubar) so the pet
    snaps to the visible work area rather than into the taskbar — the
    same convention Windows uses for "Snap to right edge".
    """
    avail = screen.availableGeometry()
    return ScreenInfo(
        name=screen.name(),
        available=Rect(avail.x(), avail.y(), avail.width(), avail.height()),
    )


def collect_screens() -> list[ScreenInfo]:   # pragma: no cover - Qt geometry
    """Snapshot Qt's screen list as pure ``ScreenInfo`` records so the
    position-restoration helpers stay testable without a
    QGuiApplication."""
    screens: list[ScreenInfo] = []
    primary = QGuiApplication.primaryScreen()
    if primary is not None:
        screens.append(screen_info(primary))
    for screen in QGuiApplication.screens():
        if screen is primary:
            continue
        screens.append(screen_info(screen))
    return screens


def screen_of(window: PetWindow):
    """The Qt screen most of the pet is on; the primary when it is on none.

    Its top-left corner does not decide: that corner is off the screen, or on
    the next one, as soon as the pet hangs over an edge."""
    frame = window.geometry()

    def shared(screen) -> int:
        area = screen.geometry().intersected(frame)
        return max(0, area.width()) * max(0, area.height())

    best = max(QGuiApplication.screens(), key=shared, default=None)
    if best is None or shared(best) == 0:
        return QGuiApplication.primaryScreen()
    return best


def placement_fields(window: PetWindow) -> dict:
    """The settings that put the pet back where it is now, also after the
    screen's resolution changed."""
    frame = window.geometry()
    return pet_screens.placement_fields(
        Rect(frame.x(), frame.y(), frame.width(), frame.height()), collect_screens())


def screen_rect_for_detector(window: PetWindow) -> QRect | None:
    """The pet's current screen in physical pixels, which is what the
    fullscreen detector's window rectangles use. Qt divides a screen's size,
    but not its position, by the display scaling."""
    screen = screen_of(window)
    if screen is None:
        return None
    area, scale = screen.geometry(), screen.devicePixelRatio()
    return QRect(area.x(), area.y(), round(area.width() * scale), round(area.height() * scale))


def apply_edge_snap(window: PetWindow) -> None:   # pragma: no cover - Qt geometry
    """Snap the pet to the nearest screen edge within its threshold."""
    screen = screen_of(window)
    if screen is None:
        return
    avail = screen.availableGeometry()
    window_rect = Rect(window.x(), window.y(), window.width(), window.height())
    screen_rect = Rect(avail.x(), avail.y(), avail.width(), avail.height())
    new_x, new_y = snap_to_screen_edges(
        window_rect, screen_rect, threshold=window.snap_threshold(),
    )
    if (new_x, new_y) != (window.x(), window.y()):
        window.move(new_x, new_y)


def _preferred_screen(window: PetWindow):   # pragma: no cover - Qt geometry
    return resolve_screen(
        str(window.setting("screen_name", "") or ""), collect_screens(),
    )


def move_to_default_corner(window: PetWindow) -> None:   # pragma: no cover - Qt geometry
    """Park the pet at the bottom-right of the preferred screen (named
    in settings, falling back to primary) — the canonical desktop-pet
    spot on a fresh install."""
    screen = _preferred_screen(window)
    if screen is None:
        return
    avail = screen.available
    x = avail.right - window.width() - DEFAULT_CORNER_MARGIN
    y = avail.bottom - window.height() - DEFAULT_CORNER_MARGIN
    window.move(x, y)


def restore_position(window: PetWindow) -> None:   # pragma: no cover - Qt geometry
    """Restore the saved ``(x, y)`` on the saved screen.

    Two-stage lookup so multi-monitor users get sensible behaviour
    across hardware changes: :func:`resolve_screen` picks the monitor
    matching the persisted name, then :func:`clamp_window_to_screen`
    ensures the saved corner still fits inside it. Falls back to the
    default corner when the saved position is absent / sentinel / the
    named monitor is gone.
    """
    pos = window.setting("position", DEFAULT_POSITION)
    if not (isinstance(pos, list) and len(pos) == POSITION_PAIR_LEN):
        move_to_default_corner(window)
        return
    x, y = int(pos[0]), int(pos[1])
    if x == -1 and y == -1:
        move_to_default_corner(window)
        return
    screen = _preferred_screen(window)
    if screen is None:
        move_to_default_corner(window)
        return
    rect = Rect(x, y, window.width(), window.height())
    new_x, new_y = clamp_window_to_screen(rect, screen)
    window.move(new_x, new_y)
