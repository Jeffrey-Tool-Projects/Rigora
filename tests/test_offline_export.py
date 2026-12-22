"""R3.5 / R3.6: settings, deterministic fixed-step frames, jobs, cancel, retry, conflicts."""
from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from rigora.puppet.document import (
    Clip,
    Composition,
    CompositionLayer,
    Motion,
    MotionSegment,
    MotionTrack,
    Parameter,
    PhysicsParticle,
    PhysicsRig,
    PuppetDocument,
)
from rigora.puppet.offline_export import (
    CANCELLED,
    DONE,
    FAILED,
    ExportJob,
    ExportQueue,
    ExportSettings,
    FrameSource,
    encoder_capabilities,
    frame_times,
    output_path,
    resolve_destination,
    validate_settings,
)


def doc() -> PuppetDocument:
    return PuppetDocument(
        parameters=[Parameter("A", -1, 1, 0), Parameter("Hair", -1, 1, 0)],
        motions=[Motion("swing", 1.0, tracks=[MotionTrack("A", [
            MotionSegment("linear", (0.0, -1.0), (1.0, 1.0))])])],
        physics_rigs=[PhysicsRig("h", "A", "Hair", [PhysicsParticle() for _ in range(3)])],
        compositions=[Composition("c", 1.0, [CompositionLayer("l", [Clip("swing")])])],
    )


def fake_render(values):
    """A frame that encodes the values, so equal frames mean equal samples."""
    frame = np.zeros((16, 16, 4), dtype=np.uint8)
    frame[..., 0] = int((values["A"] + 1) * 100)
    frame[..., 1] = int((values.get("Hair", 0) + 1) * 100)
    frame[..., 3] = 255
    return frame


def settings(**kwargs) -> ExportSettings:
    return ExportSettings(width=16, height=16, **kwargs)


def test_frame_times_are_exact_and_count_matches_duration():
    times = frame_times(settings(fps=30), 1.0)
    assert len(times) == 30
    assert times[1] == pytest.approx(1 / 30)
    assert len(frame_times(settings(fps=24, start=0.5, end=1.0), 1.0)) == 12
    assert len(frame_times(settings(fps=30), 0.01)) == 1


def test_validation_names_every_problem():
    problems = validate_settings(ExportSettings(width=8, height=17, fps=0, start=2, end=1,
                                                format="mp4", conflict="ask",
                                                physics_warmup=-1), 1.0)
    assert len(problems) >= 6
    if encoder_capabilities()["mp4"]["available"]:
        transparent_video = validate_settings(settings(format="mp4"), 1.0)
        assert any("transparency" in p for p in transparent_video)


def test_physics_warmup_and_fixed_steps_are_deterministic():
    first = FrameSource(doc(), motion="swing")
    second = FrameSource(doc(), motion="swing")
    times = frame_times(settings(fps=30), 1.0)
    a = [first.values(t, 1.0) for t in times]
    b = [second.values(t, 1.0) for t in times]
    assert a == b
    cold = FrameSource(doc(), motion="swing")
    assert cold.values(0.0, 0.0)["Hair"] != a[0]["Hair"]          # warm-up settles the chain
    document = doc()
    with pytest.raises(ValueError):
        FrameSource(document, motion="nope")


def test_snapshot_ignores_later_document_edits():
    document = doc()
    source = FrameSource(document, motion="swing")
    document.motions[0].tracks[0].segments[0].p1 = (1.0, -1.0)
    assert source.values(0.5, 0.0)["A"] == pytest.approx(0.0)


def test_png_sequence_job_and_identical_rerun(tmp_path):
    queue = ExportQueue(fake_render)
    jobs = [queue.add(ExportJob(FrameSource(doc(), motion="swing"), settings(fps=10),
                                tmp_path / name)) for name in ("a", "b")]
    queue.run_all()
    assert [j.state for j in jobs] == [DONE, DONE]
    frames_a = sorted(jobs[0].output.iterdir())
    frames_b = sorted(jobs[1].output.iterdir())
    assert len(frames_a) == 10
    for x, y in zip(frames_a, frames_b, strict=True):
        assert np.array_equal(np.asarray(Image.open(x)), np.asarray(Image.open(y)))
    assert not list(tmp_path.glob(".rigora-export-*"))


def test_cancel_and_failures_leave_no_output_and_retry_works(tmp_path):
    queue = ExportQueue(fake_render)
    job = queue.add(ExportJob(FrameSource(doc(), composition="c"), settings(fps=20),
                              tmp_path / "cancelled"))
    queue.step()
    queue.step()
    queue.cancel(job.id)
    queue.run_all()
    assert job.state == CANCELLED
    assert job.progress == 2
    assert not (tmp_path / "cancelled").exists()
    assert not list(tmp_path.glob(".rigora-*"))
    retry = queue.retry(job.id)
    queue.run_all()
    assert retry.state == DONE
    assert len(list(retry.output.iterdir())) == 20

    def broken(values):
        if values["A"] > 0:
            raise RuntimeError("encoder exploded")
        return fake_render(values)

    failing = ExportQueue(broken)
    bad = failing.add(ExportJob(FrameSource(doc(), motion="swing"), settings(fps=10),
                                tmp_path / "bad"))
    failing.run_all()
    assert bad.state == FAILED
    assert "exploded" in bad.error
    assert not (tmp_path / "bad").exists()
    with pytest.raises(ValueError):
        queue.retry(retry.id)


def test_conflict_policies(tmp_path):
    target = tmp_path / "clip.gif"
    target.write_bytes(b"old")
    assert resolve_destination(target, "overwrite") == target
    assert resolve_destination(target, "rename") == tmp_path / "clip (2).gif"
    with pytest.raises(FileExistsError):
        resolve_destination(target, "fail")
    queue = ExportQueue(fake_render)
    job = queue.add(ExportJob(FrameSource(doc(), motion="swing"),
                              settings(fps=5, conflict="fail"), tmp_path / "x"))
    (tmp_path / "x").mkdir()
    queue.run_all()
    assert job.state == FAILED
    assert "exists" in job.error


@pytest.mark.skipif(not encoder_capabilities()["gif"]["available"], reason="imageio missing")
def test_gif_export_has_the_planned_frame_count(tmp_path):
    queue = ExportQueue(fake_render)
    job = queue.add(ExportJob(FrameSource(doc(), motion="swing"), settings(fps=12, format="gif"),
                              tmp_path / "loop"))
    queue.run_all()
    assert job.state == DONE
    assert job.output.suffix == ".gif"
    with Image.open(job.output) as gif:
        assert gif.n_frames == 12


@pytest.mark.skipif(not encoder_capabilities()["gif"]["available"], reason="imageio missing")
def test_gif_plays_at_the_chosen_speed(tmp_path):
    queue = ExportQueue(fake_render)
    job = queue.add(ExportJob(FrameSource(doc(), motion="swing"), settings(fps=12, format="gif"),
                              tmp_path / "loop"))
    queue.run_all()
    with Image.open(job.output) as gif:
        delays = []
        for index in range(gif.n_frames):
            gif.seek(index)
            delays.append(gif.info["duration"])
    assert set(delays) == {80, 90}
    assert sum(delays) == 1000


def test_overwriting_a_sequence_keeps_other_files(tmp_path):
    folder = tmp_path / "out"
    (folder / "sub").mkdir(parents=True)
    for name in ("holiday.jpg", "sub/notes.txt", "frame_00000.png", "frame_00099.png"):
        (folder / name).write_text("mine", encoding="utf-8")
    queue = ExportQueue(fake_render)
    job = queue.add(ExportJob(FrameSource(doc(), motion="swing"),
                              settings(fps=5, conflict="overwrite"), folder))
    queue.run_all()
    assert job.state == DONE
    assert sorted(p.name for p in folder.iterdir()) == [
        *(f"frame_{i:05d}.png" for i in range(5)), "holiday.jpg", "sub"]
    assert (folder / "sub" / "notes.txt").read_text(encoding="utf-8") == "mine"
    assert not list(tmp_path.glob(".rigora-*"))


def test_a_destination_of_the_wrong_kind_fails_before_rendering(tmp_path):
    (tmp_path / "file").write_text("mine", encoding="utf-8")
    (tmp_path / "folder.gif").mkdir()

    def never(values):
        raise AssertionError("rendered")

    queue = ExportQueue(never)
    for name, kind in (("file", "png_sequence"), ("folder.gif", "gif")):
        queue.add(ExportJob(FrameSource(doc(), motion="swing"),
                            settings(fps=5, conflict="overwrite", format=kind), tmp_path / name))
    queue.run_all()
    assert [j.state for j in queue.jobs] == [FAILED, FAILED]
    assert (tmp_path / "file").read_text(encoding="utf-8") == "mine"


def test_shutdown_discards_the_running_job(tmp_path):
    closed = []

    class Renderer:
        def __call__(self, values):
            return fake_render(values)

        def close(self):
            closed.append(True)

    queue = ExportQueue(render_factory=lambda job: Renderer())
    job = queue.add(ExportJob(FrameSource(doc(), motion="swing"), settings(fps=10),
                              tmp_path / "x"))
    waiting = queue.add(ExportJob(FrameSource(doc(), motion="swing"), settings(fps=10),
                                  tmp_path / "y"))
    queue.step()
    queue.shutdown()
    assert (job.state, waiting.state) == (CANCELLED, CANCELLED)
    assert closed == [True]
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("name,kind,expected", [
    ("walk", "gif", "walk.gif"), ("walk v1.2", "gif", "walk v1.2.gif"),
    ("walk.GIF", "gif", "walk.GIF"), ("walk.mp4", "webm", "walk.webm"),
    ("walk v1.2", "png_sequence", "walk v1.2")])
def test_output_names_always_carry_the_format(tmp_path, name, kind, expected):
    assert output_path(tmp_path / name, kind) == tmp_path / expected


def _tone(path, seconds: float) -> str:
    import wave
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(8000)
        out.writeframes(b"\x00\x10" * int(8000 * seconds))
    return str(path)


@pytest.mark.skipif(not encoder_capabilities()["mp4"]["available"], reason="ffmpeg missing")
@pytest.mark.parametrize("kind,sound_seconds", [("webm", None), ("webm", 0.3), ("mp4", 0.3),
                                                ("mp4", 0.95), ("mp4", 2.0)])
def test_video_has_every_frame_whatever_the_sound_length(tmp_path, kind, sound_seconds):
    import imageio.v2 as imageio
    document = doc()
    if sound_seconds is not None:
        document.motions[0].sound_path = _tone(tmp_path / "tone.wav", sound_seconds)
    queue = ExportQueue(lambda values: np.repeat(np.repeat(fake_render(values), 4, 0), 4, 1))
    job = queue.add(ExportJob(FrameSource(document, motion="swing"), ExportSettings(
        width=64, height=64, fps=30, format=kind, background=(1, 1, 1, 1)), tmp_path / "clip"))
    queue.run_all()
    assert job.state == DONE, job.error
    with imageio.get_reader(str(job.output)) as reader:
        assert sum(1 for _ in reader) == 30


def test_an_unexpected_error_is_a_failure_not_a_finished_export(tmp_path):
    def explode(_):
        raise KeyError("driver")

    for queue in (ExportQueue(explode), ExportQueue(render_factory=explode)):
        job = queue.add(ExportJob(FrameSource(doc(), motion="swing"), settings(fps=5),
                                  tmp_path / "x"))
        queue.run_all()
        assert job.state == FAILED
        assert "driver" in job.error
        assert not queue.busy()


@pytest.mark.parametrize("fps", [24, 30, 50, 60, 100, 144, 240])
def test_physics_runs_in_real_time_at_every_frame_rate(fps):
    source = FrameSource(doc(), motion="swing")
    steps = []
    real = source.physics.step
    source.physics.step = lambda dt, values: steps.append(dt) or real(dt, values)
    times = frame_times(settings(fps=fps), 1.0)
    for t in times:
        source.values(t, 0.0)
    assert sum(steps) == pytest.approx(times[-1], abs=1 / 120)


def test_retry_wakes_whatever_drives_the_queue(tmp_path):
    woken = []
    queue = ExportQueue(fake_render, on_added=lambda: woken.append(1))
    job = queue.add(ExportJob(FrameSource(doc(), motion="swing"), settings(fps=5),
                              tmp_path / "x"))
    queue.cancel(job.id)
    queue.retry(job.id)
    assert len(woken) == 2
