"""``_fit_scale_and_pan``: how the streamed puppet frame fits the document (pure, no GL)."""
from __future__ import annotations

import pytest

from rigora.puppet.canvas import _fit_scale_and_pan


@pytest.mark.parametrize("doc, target, expected", [
    ((100, 200), (100, 200), (1.0, 0.0, 0.0)),        # exact fit
    ((100, 200), (400, 400), (2.0, 100.0, 0.0)),      # height-bound: bars left and right
    ((400, 100), (200, 200), (0.5, 0.0, 75.0)),       # width-bound: bars top and bottom
    ((300, 300), (90, 60), (0.2, 15.0, 0.0)),         # shrink to fit
])
def test_keeps_aspect_and_centres(doc, target, expected):
    scale, pan_x, pan_y = _fit_scale_and_pan(doc, *target)
    view = (scale, pan_x, pan_y)
    assert view == pytest.approx(expected)
    width, height = target
    assert doc[0] * scale <= width + 1e-9
    assert doc[1] * scale <= height + 1e-9


@pytest.mark.parametrize("doc", [(0, 100), (100, 0), (-5, 10), (0, 0)])
def test_empty_document_has_no_fit(doc):
    assert _fit_scale_and_pan(doc, 100, 100) is None


@pytest.mark.parametrize("ratio", [1.0, 1.25, 1.5, 2.0])
def test_the_view_fits_the_widget_at_any_display_scaling(ratio):
    """The projection and the pointer use widget units, so the fit must as well."""
    from types import SimpleNamespace

    from rigora.puppet.canvas_view import PuppetCanvasViewMixin
    view = SimpleNamespace(_user_view_locked=False, _document=SimpleNamespace(size=(1000, 2000)),
                           width=lambda: 400, height=lambda: 400,
                           devicePixelRatioF=lambda: ratio)
    PuppetCanvasViewMixin._maybe_refit_view(view)
    assert view._zoom == pytest.approx(400 / 2000 * 0.95)
    assert PuppetCanvasViewMixin._screen_to_image(view, 200, 200) == pytest.approx((500, 1000))
