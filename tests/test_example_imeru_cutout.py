"""Imeru's cutting step (examples/puppet/imeru/cutout.py): from renders to 2D parts."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

_FOLDER = Path(__file__).resolve().parents[1] / "examples" / "puppet" / "imeru"


@pytest.fixture(scope="module")
def cutout():
    spec = importlib.util.spec_from_file_location("imeru_cutout", _FOLDER / "cutout.py")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(_FOLDER))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(_FOLDER))
    return module


def test_renders_stay_inside_the_example(cutout, tmp_path, monkeypatch):
    monkeypatch.setattr(cutout, "find_blender", lambda: pytest.fail("Blender must not start"))
    with pytest.raises(ValueError, match="inside"):
        cutout.render(tmp_path)


def test_shrinking_keeps_the_edge_colour_and_carries_it_outwards(cutout):
    picture = np.zeros((16, 16, 4), np.uint8)
    picture[4:12, 4:12] = (200, 100, 50, 255)
    small = cutout.premultiplied_resize(picture, (8, 8))
    assert small[4, 4].tolist() == [200, 100, 50, 255]
    assert small[4, 1].tolist() == [200, 100, 50, 0]    # transparent, but no dark fringe
    assert small[4, 0, 3] == 0


def test_both_halves_of_a_sleeve_keep_the_disc_around_the_elbow(cutout):
    sleeve = np.zeros((200, 100, 4), np.uint8)
    sleeve[10:190, 30:70] = (40, 80, 90, 255)
    elbow, wrist = np.array([50.0, 100.0, 0.0]), np.array([50.0, 180.0, 0.0])
    upper, lower, joint = cutout.split_elbow(sleeve, elbow, wrist, (1, 2, 3))
    assert joint == pytest.approx([50.0, 100.0], abs=1.0)
    for half in (upper, lower):
        assert (half[90:111, 40:61, 3] == 255).all()
    assert upper[20, 50, 3] == 255
    assert lower[20, 50, 3] == 0
    assert upper[180, 50, 3] == 0
    assert lower[180, 50, 3] == 255
    assert (upper[..., :3] == (1, 2, 3)).all(axis=-1).any()     # the rounded end is inked
    assert not (lower[..., :3] == (1, 2, 3)).all(axis=-1).any()


def test_the_gap_behind_the_neck_is_filled(cutout):
    hair = np.zeros((450, 100, 4), np.uint8)
    hair[:, 10:30] = hair[:, 70:90] = (20, 60, 70, 255)
    filled = cutout.fill_nape(hair, 1)
    assert (filled[300, 10:90, 3] == 255).all()
    assert filled[300, 5, 3] == 0
    assert tuple(filled[300, 50, :3]) == cutout.NAPE_COLOUR
    np.testing.assert_array_equal(filled[420], hair[420])


def test_the_fringe_shadow_stays_on_the_face(cutout):
    face = np.zeros((300, 300, 4), np.uint8)
    face[100:260, 100:200] = (255, 230, 215, 255)
    face[150:170, 120:140, 3] = 0       # an eye opening still takes the shadow
    fringe = np.zeros_like(face)
    fringe[90:160, 60:240, 3] = 255
    shadow = cutout.fringe_shadow(face, fringe, 1)[..., 3]
    assert shadow[155, 130] > 0
    assert shadow[155, 160] > 0
    assert not shadow[:, :100].any()
    assert not shadow[:, 200:].any()
    assert not shadow[180:].any()


def test_cropping_past_the_picture_pads_with_nothing(cutout):
    picture = np.full((20, 20, 4), 255, np.uint8)
    out = cutout._crop(picture, (-2, 6, 4, 14))
    assert out.shape == (16, 12, 4)
    assert not out[:, :4].any()
    assert not out[8:].any()
    assert out[:8, 4:].all()
