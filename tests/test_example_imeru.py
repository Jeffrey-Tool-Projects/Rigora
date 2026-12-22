"""The bundled mascot: her parts, the movement taken from her 3D model, and the live controls."""

from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from rigora.puppet.document_io import load_puppet
from rigora.puppet.format_schema import check_puppet_file
from rigora.puppet.hit_test import hit_test
from rigora.puppet.runtime import (
    compose_all_drawables,
    default_parameter_values,
    resolve_drawable_opacity,
)
from rigora.puppet.standard_params import standard_parameter_ids

ROOT = Path(__file__).resolve().parents[1]
RIG = ROOT / "examples/puppet/imeru.puppet"
ART = ROOT / "examples/puppet/imeru/artwork"


@pytest.fixture(scope="module")
def doc():
    return load_puppet(RIG)


def test_bundled_archive_is_valid_and_the_only_example():
    report = check_puppet_file(RIG)
    assert report["valid"]
    assert report["issues"] == []
    assert sorted(p.name for p in RIG.parent.glob("*.puppet")) == ["imeru.puppet"]


def test_every_part_shows_its_stored_picture(doc):
    assert doc.size == (1024, 1664)
    with np.load(ART / "parts/parts.npz", allow_pickle=False) as data:
        bounds = {name.split("/")[0]: data[name] for name in data.files if "/bounds" in name}
    for d in doc.drawables:
        name = Path(d.texture).stem
        assert doc.textures[d.texture] == (ART / f"parts/{name}.png").read_bytes()
        if d.id == "face" or d.id.startswith("hit_"):
            continue        # the face is stored with the mouth open and rests with it shut
        x0, y0, x1, y1 = bounds[name]
        placed = np.asarray(d.uvs) * (x1 - x0, y1 - y0) + (x0, y0 + 64)
        np.testing.assert_allclose(placed, d.vertices, atol=1e-3)


def test_parts_are_separate_layers_in_front_of_each_other(doc):
    order = [d.id for d in sorted(doc.drawables, key=lambda d: d.draw_order)]
    front_to_back = ("brow_r", "bangs", "side_r", "lash_r", "face", "iris_r", "eye_white",
                     "jacket", "body", "hair_back")
    positions = [order.index(name) for name in front_to_back]
    assert positions == sorted(positions, reverse=True)
    assert len({d.texture for d in doc.drawables}) > 30


def test_pictures_end_in_transparent_pixels(doc):
    for name, data in doc.textures.items():
        with Image.open(io.BytesIO(data)) as image:
            alpha = np.asarray(image.convert("RGBA"))[..., 3]
        edge = np.concatenate([alpha[0], alpha[-1], alpha[:, 0], alpha[:, -1]])
        assert edge.max() <= 2, name


def test_every_parameter_has_a_visual_binding(doc):
    ids = {p.id for p in doc.parameters}
    assert ids == set(standard_parameter_ids()) | {
        "ParamArmRA",
        "ParamArmRB",
        "ParamArmLA",
        "ParamArmLB",
    }
    bound = {p.id for p in doc.parameters if p.keys}
    for d in doc.drawables:
        for attr in ("vertex_morphs", "opacity_keys", "multiply_color_keys"):
            bound.update(item["parameter"] for item in getattr(d, attr) or [])
    assert ids == bound


def _alpha_at(doc, name, point):
    """The opacity of a part's own picture at a canvas point (rest pose)."""
    d = doc.drawable(name)
    uv, xy = np.asarray(d.uvs), np.asarray(d.vertices)
    low, high = xy.argmin(axis=0), xy.argmax(axis=0)
    with Image.open(io.BytesIO(doc.textures[d.texture])) as image:
        alpha = np.asarray(image.convert("RGBA"))[..., 3]
    at = []
    for axis, size in ((0, alpha.shape[1]), (1, alpha.shape[0])):
        a, b = low[axis], high[axis]
        share = (point[axis] - xy[a, axis]) / (xy[b, axis] - xy[a, axis])
        at.append(int((uv[a, axis] + share * (uv[b, axis] - uv[a, axis])) * size))
    return alpha[at[1], at[0]]


@pytest.mark.parametrize("side", ["r", "l"])
def test_upper_arm_and_forearm_overlap_around_the_elbow(doc, side):
    elbow = next(d for d in doc.deformers if d.id == f"elbow_{side}")
    assert elbow.drawables == [f"forearm_{side}", f"hand_{side}", f"hand_open_{side}"]
    x, y = elbow.form["anchor"]
    for dx, dy in ((0, 0), (18, 0), (-18, 0), (0, 18), (0, -18)):
        for part in ("upper_arm", "forearm"):
            assert _alpha_at(doc, f"{part}_{side}", (x + dx, y + dy)) > 250, (part, dx, dy)


@pytest.mark.parametrize("side", ["r", "l"])
def test_wave_lifts_hand_without_stretching(doc, side):
    values = default_parameter_values(doc)
    rest = compose_all_drawables(doc, values)
    wave = compose_all_drawables(
        doc, {**values, f"ParamArm{side.upper()}A": 1.0, f"ParamArm{side.upper()}B": 0.86}
    )
    shoulder = next(d for d in doc.deformers if d.id == f"shoulder_{side}")
    a, b = np.asarray(rest[f"hand_open_{side}"]), np.asarray(wave[f"hand_open_{side}"])
    assert b[:, 1].mean() < shoulder.form["anchor"][1] < a[:, 1].mean()
    np.testing.assert_allclose(
        np.linalg.norm(a - a.mean(axis=0), axis=1),
        np.linalg.norm(b - b.mean(axis=0), axis=1),
        atol=0.001,
    )


def _gap(vertices, uvs, upper, lower):
    """The distance between two points of a mesh given by their texture coordinates."""
    ends = [np.linalg.norm(np.asarray(uvs) - uv, axis=1).argmin() for uv in (upper, lower)]
    return np.asarray(vertices)[ends[1], 1] - np.asarray(vertices)[ends[0], 1]


def _face_uv(x, y):
    with np.load(ART / "parts/parts.npz", allow_pickle=False) as data:
        x0, y0, x1, y1 = data["face/bounds"]
    return np.array([(x - x0) / (x1 - x0), (y - y0) / (y1 - y0)])


@pytest.mark.parametrize(("side", "x"), [("r", 477.0), ("l", 547.0)])
def test_blink_and_smile_close_the_lids_over_the_eye(doc, side, x):
    values = default_parameter_values(doc)
    face = doc.drawable("face")
    lids = _face_uv(x, 179.0), _face_uv(x, 205.0)
    gap = {}
    for name, change in (("open", {}), ("shut", {f"ParamEye{side.upper()}Open": 0.0}),
                         ("smile", {f"ParamEye{side.upper()}Smile": 1.0})):
        posed = compose_all_drawables(doc, {**values, **change})["face"]
        gap[name] = _gap(posed, face.uvs, *lids)
    assert gap["open"] > 20.0
    assert gap["shut"] < 0.4 * gap["open"]
    assert gap["smile"] < 0.4 * gap["open"]


@pytest.mark.parametrize("side", ["r", "l"])
def test_a_blink_during_a_smile_leaves_the_smiling_lashes_alone(doc, side):
    smiling = {**default_parameter_values(doc), f"ParamEye{side.upper()}Smile": 1.0}
    both = {**smiling, f"ParamEye{side.upper()}Open": 0.0}
    assert resolve_drawable_opacity(doc.drawable(f"lash_{side}"), smiling) == 0.0
    assert resolve_drawable_opacity(doc.drawable(f"smile_{side}"), smiling) == 1.0
    np.testing.assert_allclose(
        compose_all_drawables(doc, smiling)[f"smile_{side}"],
        compose_all_drawables(doc, both)[f"smile_{side}"], atol=1e-6)


@pytest.mark.parametrize("side", ["r", "l"])
def test_gaze_moves_the_iris_and_leaves_the_eye_white(doc, side):
    values = default_parameter_values(doc)
    rest = compose_all_drawables(doc, values)
    looked = compose_all_drawables(doc, {**values, "ParamEyeBallX": 1.0})
    moved = np.asarray(looked[f"iris_{side}"]) - np.asarray(rest[f"iris_{side}"])
    assert moved[:, 0].min() > 3.0
    assert np.abs(moved[:, 1]).max() < 1e-6
    np.testing.assert_allclose(rest["eye_white"], looked["eye_white"])


def test_the_mouth_rests_shut_and_opens(doc):
    values = default_parameter_values(doc)
    face = doc.drawable("face")
    lips = _face_uv(512.0, 237.0), _face_uv(512.0, 252.0)
    shut = _gap(compose_all_drawables(doc, values)["face"], face.uvs, *lips)
    opened = _gap(compose_all_drawables(doc, {**values, "ParamMouthOpenY": 1.0})["face"],
                  face.uvs, *lips)
    assert shut < 2.5
    assert opened > 12.0


def test_cheeks_fade_in(doc):
    values = default_parameter_values(doc)
    for side in ("r", "l"):
        cheek = doc.drawable(f"cheek_{side}")
        assert resolve_drawable_opacity(cheek, values) == 0.0
        assert resolve_drawable_opacity(cheek, {**values, "ParamCheek": 1.0}) > 0.5


def test_breathing_keeps_legs_and_feet_planted(doc):
    values = default_parameter_values(doc)
    rest = np.asarray(compose_all_drawables(doc, values)["body"])
    breath = np.asarray(compose_all_drawables(doc, {**values, "ParamBreath": 1.0})["body"])
    np.testing.assert_allclose(rest[rest[:, 1] > 790], breath[rest[:, 1] > 790], atol=0.001)
    assert np.abs(rest - breath).max() > 1.0


TURNS = ("ParamAngleX", "ParamAngleY", "ParamAngleZ", "ParamBodyAngleX", "ParamBodyAngleY",
         "ParamBodyAngleZ", "ParamHairFront", "ParamHairSide", "ParamHairBack")


def _signed_areas(drawable, vertices):
    tri = np.asarray(vertices)[np.asarray(drawable.indices).reshape(-1, 3)]
    a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]


@pytest.mark.parametrize("parameter", TURNS)
def test_turning_and_swaying_fold_no_part_over(doc, parameter):
    values = default_parameter_values(doc)
    rest = compose_all_drawables(doc, values)
    base = {d.id: _signed_areas(d, rest[d.id]) for d in doc.drawables}
    for value in (-1.0, 1.0):
        posed = compose_all_drawables(doc, {**values, parameter: value})
        for d in doc.drawables:
            solid = np.abs(base[d.id]) > 0.5        # the shut lips are folded flat at rest
            assert (base[d.id] * _signed_areas(d, posed[d.id]))[solid].min() > 0.0, d.id


def test_a_head_turn_moves_near_parts_further_than_far_ones(doc):
    values = default_parameter_values(doc)
    rest = compose_all_drawables(doc, values)
    turned = compose_all_drawables(doc, {**values, "ParamAngleX": 1.0})

    def shift(name):
        return float((np.asarray(turned[name]) - np.asarray(rest[name]))[:, 0].mean())

    assert shift("hairpin") > shift("face") > shift("earrings") > shift("hair_back")


def test_crown_and_jacket_have_distinct_hit_responses(doc):
    assert hit_test(doc, 510, 110) == "Head"
    assert hit_test(doc, 510, 400) == "Body"
    assert hit_test(doc, 30, 1400) is None


def test_the_hit_areas_follow_the_head(doc):
    values = {**default_parameter_values(doc), "ParamAngleY": 1.0, "ParamBodyAngleX": 1.0}
    rest = np.asarray(doc.drawable("hit_head").vertices)
    posed = np.asarray(compose_all_drawables(doc, values)["hit_head"])
    assert (posed[:, 0] > rest[:, 0]).all()


def test_motions_expressions_and_pet_script_remain_compatible(doc):
    assert {m.name: m.group for m in doc.motions} == {
        "idle_breath": "Idle",
        "idle_look": "Idle",
        "tap_head": "TapHead",
        "greet": "Gesture",
        "wave": "Gesture",
        "surprised": "Gesture",
        "shy": "TapBody",
        "sleepy": "Gesture",
    }
    assert {e.name for e in doc.expressions} == {
        "smile",
        "happy",
        "surprised",
        "sad",
        "angry",
        "blush",
        "sleepy",
    }
    assert {a.id: a.motion for a in doc.hit_areas} == {"Head": "TapHead", "Body": "TapBody"}
    ids = {p.id for p in doc.parameters}
    for motion in doc.motions:
        assert {t.param_id for t in motion.tracks} <= ids
    for chain in doc.physics_rigs:
        assert {chain.input_param, chain.output_param} <= ids
    script = json.loads((ROOT / "examples/desktop_pet/imeru.petscript.json").read_text(encoding="utf-8"))
    assert set(script["hit_responses"]) == {a.id for a in doc.hit_areas}
    assert set(script["motion_lines"]) <= {m.name for m in doc.motions}


def test_builder_packs_the_stored_parts_without_starting_blender(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("imeru_build", ART.parent / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def reject_render(*args, **kwargs):
        pytest.fail("The default build must not start Blender")

    monkeypatch.setattr(module.render3d, "render", reject_render)
    monkeypatch.setattr(module.cutout, "render", reject_render)
    output = tmp_path / "imeru.puppet"
    report = module.build(output)
    assert report["valid"]
    assert not report["issues"]
    built, bundled = load_puppet(output), load_puppet(RIG)
    assert built.textures == bundled.textures
    assert [d.id for d in built.drawables] == [d.id for d in bundled.drawables]
    for ours, theirs in zip(built.drawables, bundled.drawables, strict=True):
        np.testing.assert_allclose(ours.vertices, theirs.vertices, atol=1e-3)


def test_the_packaged_copy_is_the_same_file():
    packaged = ROOT / "rigora/resources/examples/puppet/imeru.puppet"
    assert packaged.read_bytes() == RIG.read_bytes()


def test_ribbon_stays_with_the_upper_arm_when_the_elbow_bends(doc):
    values = default_parameter_values(doc)
    rest = compose_all_drawables(doc, values)
    bent = compose_all_drawables(doc, {**values, "ParamArmLB": 1.0})
    raised = compose_all_drawables(doc, {**values, "ParamArmLA": 1.0})
    np.testing.assert_allclose(rest["ribbon"], bent["ribbon"], atol=1e-3)
    assert np.abs(np.asarray(raised["ribbon"]) - np.asarray(rest["ribbon"])).max() > 20.0


@pytest.mark.parametrize("sign", [-1, 1])
def test_combined_turn_and_wave_stays_inside_canvas(doc, sign):
    values = default_parameter_values(doc)
    values.update(dict.fromkeys(TURNS, sign))
    values.update(ParamArmLA=1., ParamArmLB=.86, ParamArmRA=1., ParamArmRB=.86)
    posed = compose_all_drawables(doc, values)
    for drawable in doc.drawables:
        if resolve_drawable_opacity(drawable, values) > 0:
            vertices = np.asarray(posed[drawable.id])
            assert (vertices.min(axis=0) >= (0, 0)).all(), drawable.id
            assert (vertices.max(axis=0) <= doc.size).all(), drawable.id
