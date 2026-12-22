"""What is saved can be opened again, and a damaged file is reported, never raised raw."""
from __future__ import annotations

import contextlib
import zipfile

import pytest

from rigora.puppet.document import Drawable, Expression, Motion, PuppetDocument
from rigora.puppet.document_io import (
    PuppetFormatError,
    from_zip_bytes,
    load_puppet,
    save_puppet,
    to_zip_bytes,
)
from rigora.puppet.format_schema import check_puppet_file


def _doc(**kwargs) -> PuppetDocument:
    return PuppetDocument(size=(8, 8), **kwargs)


def test_duplicate_names_keep_every_motion_and_expression():
    doc = _doc(motions=[Motion("idle", 1.0), Motion("idle", 9.0), Motion("idle (2)", 5.0)],
               expressions=[Expression("smile"), Expression("smile")])
    loaded = from_zip_bytes(to_zip_bytes(doc))
    assert [(m.name, m.duration) for m in loaded.motions] == [
        ("idle", 1.0), ("idle (2)", 9.0), ("idle (2) (2)", 5.0)]
    assert [e.name for e in loaded.expressions] == ["smile", "smile (2)"]
    assert [m.name for m in doc.motions] == ["idle", "idle", "idle (2)"]     # untouched


def test_a_backslash_in_a_name_survives(tmp_path):
    path = tmp_path / "a.puppet"
    save_puppet(_doc(motions=[Motion("walk\\run", 1.0), Motion("walk/run", 2.0)]), path)
    assert [m.duration for m in load_puppet(path).motions] == [1.0, 2.0]
    assert load_puppet(path).motions[0].name == "walk\\run"
    assert check_puppet_file(path)["schema_errors"] == []


@pytest.mark.parametrize("doc", [
    _doc(motions=[Motion("bad", float("nan"))]),
    _doc(motions=[Motion("bad", float("inf"))]),
    _doc(motions=[Motion("nul\0", 1.0)]),
    _doc(textures={"textures/a\\b.png": b"x"}),
])
def test_what_could_not_be_opened_again_is_refused_and_the_old_file_stays(tmp_path, doc):
    path = tmp_path / "good.puppet"
    save_puppet(_doc(), path)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        save_puppet(doc, path)
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


def test_every_damaged_byte_is_a_format_error(tmp_path):
    path = tmp_path / "a.puppet"
    save_puppet(_doc(motions=[Motion(f"m{i}", 1.0) for i in range(5)]), path)
    data = path.read_bytes()
    for offset in range(0, len(data), 29):
        broken = bytearray(data)
        broken[offset] ^= 0xFF
        path.write_bytes(bytes(broken))
        for read in (lambda: load_puppet(path), lambda b=broken: from_zip_bytes(bytes(b))):
            with contextlib.suppress(PuppetFormatError):
                read()
        check_puppet_file(path)


def test_deeply_nested_json_is_a_format_error(tmp_path):
    path = tmp_path / "deep.puppet"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("puppet.json", "[" * 100_000)
    with pytest.raises(PuppetFormatError):
        load_puppet(path)
    assert not check_puppet_file(path)["valid"]


@pytest.mark.parametrize("member,old,new", [
    ("motions/m.json", '"loop": false', '"loop": false, "sound_path": 5'),
    ("motions/m.json", '"loop": false', '"loop": false, "group": ["x"]'),
    ("puppet.json", '"blend_mode": "normal"', '"blend_mode": "normal", "clip_mask": 3'),
    ("puppet.json", '"version": 1', '"version": 1.0'),
])
def test_a_wrong_type_is_reported_instead_of_crashing_the_checker(tmp_path, member, old, new):
    doc = _doc(motions=[Motion("m", 1.0)],
               drawables=[Drawable("d", "textures/d.png", [(0.0, 0.0)], [], [(0.0, 0.0)])])
    path, broken = tmp_path / "a.puppet", tmp_path / "b.puppet"
    save_puppet(doc, path)
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(broken, "w") as target:
        for name in source.namelist():
            text = source.read(name)
            if name == member:
                assert old.encode() in text
                text = text.replace(old.encode(), new.encode(), 1)
            target.writestr(name, text)
    with pytest.raises(PuppetFormatError):
        load_puppet(broken)
    report = check_puppet_file(broken)
    assert not report["valid"]
    assert report["load_error"]


def test_exclusive_minimum_is_checked():
    from rigora.puppet.schema_check import validate
    schema = {"type": "number", "exclusiveMinimum": 0}
    assert validate(0.1, schema) == []
    assert validate(0, schema)
    assert validate(-3, schema)
