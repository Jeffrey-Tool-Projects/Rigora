"""Regressions of the animation and rigging editors: drags, undo, dialogs and baking."""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView, QTableWidgetItem, QWidget

from rigora.puppet.audio_lipsync import rms_envelope
from rigora.puppet.bone_tree_dock import BoneTreeDock
from rigora.puppet.canvas import PuppetCanvas
from rigora.puppet.composition import bake_composition
from rigora.puppet.composition_dialog import CompositionDialog
from rigora.puppet.document import (
    Clip,
    Composition,
    CompositionLayer,
    Deformer,
    Drawable,
    Expression,
    Motion,
    MotionSegment,
    MotionTrack,
    Parameter,
    PhysicsParticle,
    PhysicsRig,
    PuppetDocument,
)
from rigora.puppet.document_session import DocumentSession
from rigora.puppet.expression_dock import ExpressionDock
from rigora.puppet.motion_compress import compress_track
from rigora.puppet.motion_dock import MotionDock
from rigora.puppet.motion_keys import keys, move_keys, scale_keys
from rigora.puppet.motion_recorder import MotionRecorder
from rigora.puppet.motion_sampler import sample_track
from rigora.puppet.motion_timeline import MotionTimelineWidget
from rigora.puppet.parameter_dock import ParameterDock
from rigora.puppet.part_templates import apply_template
from rigora.puppet.physics_dialog import PhysicsDialog
from rigora.puppet.physics_tools import PresetStore, rig_to_preset
from rigora.puppet.symmetrize import mirror_drawable, mirror_id
from rigora.puppet.workspace_edits import run_document_edit


def line(*points) -> MotionTrack:
    return MotionTrack("ParamA", [MotionSegment("linear", a, b)
                                  for a, b in zip(points, points[1:], strict=False)])


def rig(*motions: Motion, **extra) -> PuppetDocument:
    return PuppetDocument(parameters=[Parameter("ParamA", -1, 1, 0)], motions=list(motions), **extra)


# ---- dragging keys on the timeline -----------------------------------------------


@pytest.fixture
def timeline(qapp):
    view = MotionTimelineWidget()
    view.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    view.resize(860, 300)
    view.show()
    track = line((0.0, 0.0), (0.25, 0.5), (0.5, -0.5), (1.0, 0.0))
    track.segments[1] = MotionSegment("cubic-bezier", (0.25, 0.5), (0.5, -0.5),
                                      (0.3, 0.5), (0.45, -0.5))
    view.set_track(Motion("m", 1.0, tracks=[track]), track)
    yield view
    view.deleteLater()


def _drag(view, start, *stops):
    at = [view.mapFromScene(view._scene_point(*point)) for point in (start, *stops)]
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=at[0])
    seen = []
    for point in at[1:]:
        QTest.mouseMove(view.viewport(), point)
        seen.append(keys(view.track()))
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=at[-1])
    return seen


def test_a_key_follows_the_mouse_until_it_is_released(timeline):
    seen = _drag(timeline, (0.25, 0.5), (0.3, 0.4), (0.35, 0.2), (0.4, 0.0))
    assert [round(points[1][0], 2) for points in seen] == [0.3, 0.35, 0.4]
    points = keys(timeline.track())
    assert points[1] == pytest.approx((0.4, 0.0), abs=0.01)
    assert points[2] == (0.5, -0.5)
    assert timeline.track().segments[1].c0[1] == pytest.approx(0.0, abs=0.01)


def test_a_dragged_key_stops_at_its_neighbour(timeline):
    _drag(timeline, (0.25, 0.5), (0.9, 0.5))
    assert 0.49 < keys(timeline.track())[1][0] < 0.5


def test_dragging_one_selected_key_moves_them_all(timeline):
    timeline.select_keys([1, 2])
    _drag(timeline, (0.5, -0.5), (0.6, -0.45), (0.7, -0.4))
    points = keys(timeline.track())
    assert [round(t, 2) for t, _v in points] == [0.0, 0.45, 0.7, 1.0]
    assert points[1][1] == pytest.approx(0.6, abs=0.01)
    assert timeline.selected_keys() == [1, 2]


def test_a_bezier_handle_drags_inside_its_segment(timeline):
    _drag(timeline, (0.45, -0.5), (0.4, 0.0), (0.8, 0.25))
    segment = timeline.track().segments[1]
    assert segment.c1 == pytest.approx((0.5, 0.25), abs=0.01)
    assert keys(timeline.track())[2] == (0.5, -0.5)


# ---- key operations --------------------------------------------------------------


def test_a_group_move_is_cut_short_as_a_group():
    track = line((0.0, 0.0), (1.0, 1.0), (2.0, 0.0), (3.0, 1.0))
    move_keys(track, [2, 3], 5.0, 0.0, duration=3.5)
    assert [t for t, _v in keys(track)] == [0.0, 1.0, 2.5, 3.5]
    move_keys(track, [2, 3], 0.0, 0.25, snap=1.0)       # a value change leaves the times
    assert keys(track)[2:] == [(2.5, 0.25), (3.5, 1.25)]
    move_keys(track, [1, 2], 0.3, 0.0, snap=0.5)
    assert [t for t, _v in keys(track)] == [0.0, 1.5, 3.0, 3.5]


def test_scaling_never_reorders_keys():
    track = line((0.0, 0.0), (1.0, 1.0), (2.0, 0.0))
    with pytest.raises(ValueError, match="before them"):
        scale_keys(track, [1, 2], 0.1, pivot=-1.0)


def test_sampling_picks_the_same_segment_as_a_walk_through_all():
    track = line(*[(i / 10, (i * 7 % 11) / 11) for i in range(60)])
    for t in np.linspace(-0.5, 6.5, 400):
        inside = next((s for s in track.segments if s.p0[0] <= t <= s.p1[0]), None)
        if inside is None:
            expected = track.segments[0].p0[1] if t < 0 else track.segments[-1].p1[1]
        else:
            u = (t - inside.p0[0]) / (inside.p1[0] - inside.p0[0])
            expected = inside.p0[1] + (inside.p1[1] - inside.p0[1]) * u
        assert sample_track(track, float(t)) == pytest.approx(expected, abs=1e-12)


def test_compressing_keeps_jumps():
    track = MotionTrack("ParamA", [MotionSegment("linear", (0.0, 0.0), (1.0, 0.0)),
                                   MotionSegment("linear", (1.0, 1.0), (2.0, 1.0))])
    packed = compress_track(track, tol=0.01)
    assert [sample_track(packed, t) for t in (0.5, 1.5)] == [0.0, 1.0]


# ---- undo and refused edits ------------------------------------------------------


@pytest.fixture
def canvas(qapp):
    canvas = PuppetCanvas()
    yield canvas
    canvas.deleteLater()


def test_the_player_keeps_editing_the_documents_motion_after_undo(canvas):
    session = DocumentSession()
    session.bind(rig(Motion("wave", 1.0, tracks=[line((0.0, 0.0), (1.0, 1.0))])), saved=True)
    canvas.load_document(session.document)
    dock = MotionDock(canvas)
    dock.select_motion("wave")
    with session.transaction("Edit"):
        session.document.motions[0].duration = 2.0
    session.undo()
    canvas.load_document(session.document)
    assert dock.player().motion() is session.document.motions[0]
    canvas.load_document(rig(Motion("wave", 3.0)))
    assert dock.player().motion() is None           # another rig's motion of that name
    dock.player().shutdown()


def test_a_refused_edit_reloads_what_was_rolled_back():
    session = DocumentSession()
    session.bind(rig(), saved=True)
    shown, said = [], []
    workspace = SimpleNamespace(
        session=session, _canvas=SimpleNamespace(load_document=lambda doc: shown.append(
            list(doc.parameters))),
        _update_session_actions=lambda: None,
        _announce=lambda key, fallback, **fmt: said.append(fallback.format(**fmt)))

    def edit(document):
        document.parameters.clear()
        raise ValueError("no")
    assert run_document_edit(workspace, "Smooth weights", edit) is None
    assert [p.id for p in shown[0]] == ["ParamA"]
    assert said == ["Smooth weights failed: no"]
    assert run_document_edit(workspace, "Edit", lambda document: 5) == 5


def test_the_loop_box_reports_an_edit_and_the_playhead_moves_while_playing(canvas):
    canvas.load_document(rig(Motion("wave", 2.0, loop=False,
                                    tracks=[line((0.0, 0.0), (2.0, 1.0))])))
    dock = MotionDock(canvas)
    dock.select_motion("wave")
    edits = []
    dock.motion_edited.connect(lambda: edits.append(True))
    dock._loop_box.setChecked(True)
    assert edits == [True]
    assert canvas.document().motions[0].loop
    dock.player().play()
    assert dock._playhead_timer.isActive()
    dock.player()._elapsed = 5.0                    # the third time round
    dock._show_playhead()
    assert dock._scrub.value() == 500
    assert dock._time_label.text() == "1.00 / 2.00 s"
    dock.player().pause()
    assert not dock._playhead_timer.isActive()
    dock.player().shutdown()


def test_a_take_that_ends_by_itself_is_reported(canvas):
    canvas.load_document(rig())
    recorder = MotionRecorder(canvas)
    states = []
    recorder.recording_changed.connect(states.append)
    recorder.start("take")
    recorder.cancel()
    recorder.cancel()
    recorder.start("take")
    recorder.stop()
    assert states == [True, False, True, False]


def test_expression_buttons_and_key_previews_show_what_the_rig_does(canvas):
    canvas.load_document(rig(expressions=[Expression("smile")]))
    expressions, parameters = ExpressionDock(canvas), ParameterDock(canvas)
    canvas.add_expression("smile")                  # a hit area does it this way
    assert expressions.buttons()["smile"].isChecked()
    canvas.remove_expression("smile")
    assert not expressions.buttons()["smile"].isChecked()
    parameters.preview_key("ParamA", 0.5)
    slider = parameters.slider_for("ParamA")
    assert slider.value() == round(slider.maximum() * 0.75)
    assert canvas.parameter_values()["ParamA"] == 0.5


# ---- bones and mirroring ---------------------------------------------------------


def test_dropping_a_bone_on_another_makes_it_a_child(canvas, qapp):
    canvas.load_document(rig(deformers=[Deformer(name, "rotation", None, [], {})
                                        for name in ("root", "arm", "hand")]))
    dock = BoneTreeDock(canvas)
    changes = []
    dock.hierarchy_changed.connect(lambda: changes.append(True))
    tree = dock.tree()

    def drop(child, target, place):
        items = {item.text(0): item for item in _rows(tree)}
        tree.setCurrentItem(items[child])
        point = tree.visualItemRect(items[target]).center() if target else QPoint(5, 5000)
        tree.dropIndicatorPosition = lambda: place
        event = QDropEvent(QPointF(point), Qt.DropAction.MoveAction, QMimeData(),
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        tree.dropEvent(event)
        assert event.dropAction() == Qt.DropAction.IgnoreAction     # Qt removes no row
        qapp.processEvents()
        return {d.id: d.parent for d in canvas.document().deformers}

    on = QAbstractItemView.DropIndicatorPosition.OnItem
    below = QAbstractItemView.DropIndicatorPosition.BelowItem
    assert drop("arm", "root", on) == {"root": None, "arm": "root", "hand": None}
    assert drop("hand", "arm", below)["hand"] == "root"
    assert drop("root", "hand", on)["root"] is None                 # its own descendant
    assert drop("hand", None, QAbstractItemView.DropIndicatorPosition.OnViewport)["hand"] is None
    assert len(changes) == 3


def _rows(tree):
    stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    while stack:
        item = stack.pop()
        yield item
        stack.extend(item.child(i) for i in range(item.childCount()))


@pytest.mark.parametrize("source,expected", [
    ("arm_L", "arm_R"), ("Arm_Right", "Arm_Left"), ("LEFT_eye", "RIGHT_eye"), ("R_hand", "L_hand"),
])
def test_mirrored_names_keep_their_case(source, expected):
    assert mirror_id(source) == expected


def test_mirroring_turns_morphs_around_and_drops_cached_arrays():
    drawable = Drawable("eye_l", "t.png", [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)], [0, 1, 2],
                        [(0, 0)] * 3, vertex_morphs=[{
                            "parameter": "ParamA", "delta_at_max": [[2.0, 1.0]] * 3,
                            "_np_max": np.ones(3)}])
    drawable._np_vertices = np.zeros((3, 2))
    mirrored = mirror_drawable(drawable, axis_x=5.0)
    assert mirrored.vertex_morphs == [{"parameter": "ParamA", "delta_at_max": [[-2.0, 1.0]] * 3}]
    assert not hasattr(mirrored, "_np_vertices")
    assert drawable.vertex_morphs[0]["delta_at_max"] == [[2.0, 1.0]] * 3


# ---- templates, baking, lip-sync -------------------------------------------------


def _quad(name):
    return Drawable(name, "t.png", [(0, 0), (9, 0), (9, 9), (0, 9)], [0, 1, 2, 0, 2, 3], [(0, 0)] * 4)


def test_a_blink_template_leaves_the_eyes_open():
    document = PuppetDocument(drawables=[_quad("a"), _quad("b")])
    apply_template(document, "eye_blink", {"left_open": ["a"], "left_closed": ["b"]})
    eye = document.parameter("ParamEyeLOpen")
    assert (eye.min, eye.max, eye.default) == (0.0, 1.0, 1.0)


def test_a_tilt_uses_the_whole_range_of_its_parameter():
    document = PuppetDocument(drawables=[_quad("a")],
                              parameters=[Parameter("ParamAngleZ", -30, 30, 0)])
    apply_template(document, "head_turn", {"head": ["a"]})
    assert [key.value for key in document.parameter("ParamAngleZ").keys] == [-30, 0, 30]


def test_a_baked_composition_ends_where_its_clips_end():
    document = rig(Motion("up", 1.0, tracks=[line((0.0, 0.0), (1.0, 1.0))]))
    baked = bake_composition(document, Composition("c", 1.0, [
        CompositionLayer("base", [Clip("up")])]), fps=10)
    assert keys(baked.tracks[0])[-1] == pytest.approx((1.0, 1.0))


def test_the_mouth_does_not_drift_from_the_sound():
    rate, fps = 16000, 30
    samples = np.zeros(rate * 60)
    samples[rate * 59:] = 0.5
    loud = np.flatnonzero(rms_envelope(samples, rate, fps) > 0.4)
    assert loud[0] == 59 * fps
    assert loud[-1] == 60 * fps - 1


# ---- dialogs ---------------------------------------------------------------------


def test_compositions_keep_what_was_not_edited(qapp):
    exact = Clip("gone", start=0.123456789, weight=1 / 3)
    document = rig(Motion("up", 1.0), compositions=[
        Composition("c", 1.23456789, [CompositionLayer("base", [exact])])])
    dialog = CompositionDialog(None, document)
    dialog.store()
    assert dialog.result() == document.compositions
    dialog.duration.setValue(2.0)
    dialog.store()
    assert dialog.result()[0].duration == 2.0
    dialog.deleteLater()


def _physics() -> PuppetDocument:
    return PuppetDocument(
        parameters=[Parameter(name, -1, 1, 0) for name in ("A", "B", "C")],
        physics_rigs=[
            PhysicsRig("one", "A", "B", [PhysicsParticle(1.23456789, 0.5, 10)], (0.0, -9.80665)),
            PhysicsRig("two", "Missing", "C", [PhysicsParticle() for _ in range(20)])])


def test_physics_chains_keep_edits_when_switching_and_nothing_else_changes(qapp, tmp_path):
    parent, document = QWidget(), _physics()
    dialog = PhysicsDialog(parent, document, PresetStore(tmp_path / "p.json"))
    dialog.chains.setCurrentRow(1)
    dialog.chains.setCurrentRow(0)
    assert dialog.result_rigs() == document.physics_rigs
    dialog.table.setItem(0, 2, QTableWidgetItem("20"))
    dialog.chains.setCurrentRow(1)
    first = dialog.result_rigs()[0]
    assert (first.chain[0].spring, first.chain[0].mass, first.gravity[1]) == \
        (20.0, 1.23456789, -9.80665)
    dialog.chains.setCurrentRow(0)
    dialog.table.setItem(0, 0, QTableWidgetItem("heavy"))
    dialog.chains.setCurrentRow(1)
    assert dialog.chains.currentRow() == 0
    assert "number" in dialog.message.text()
    parent.deleteLater()


@pytest.mark.parametrize("content", ["{broken", '{"presets": [1]}', "[]"])
def test_a_damaged_preset_file_is_not_overwritten(tmp_path, content):
    path = tmp_path / "presets.json"
    path.write_text(content, encoding="utf-8")
    store = PresetStore(path)
    assert "hair_short" in store.names()
    preset = rig_to_preset(_physics().physics_rigs[0])
    with pytest.raises(ValueError, match="cannot read"):
        store.save("mine", preset)
    assert path.read_text(encoding="utf-8") == content


def test_saving_a_preset_keeps_entries_this_version_cannot_use(tmp_path):
    path = tmp_path / "presets.json"
    path.write_text(json.dumps({"presets": {"newer": {"chain": "x"}}}), encoding="utf-8")
    PresetStore(path).save("mine", rig_to_preset(_physics().physics_rigs[0]))
    assert set(json.loads(path.read_text(encoding="utf-8"))["presets"]) == {"newer", "mine"}
