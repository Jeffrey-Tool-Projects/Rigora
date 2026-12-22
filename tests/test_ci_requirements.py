"""The test job's pinned requirements cover what pyproject.toml asks for."""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
PINNED = (ROOT / "packaging" / "requirements-ci.txt").read_text(encoding="utf-8")


def _name(requirement: str) -> str:
    name = re.match(r"[A-Za-z0-9._-]+", requirement).group()
    return re.sub(r"[-_.]+", "-", name).lower()


@pytest.mark.parametrize(
    "requirement", [*PROJECT["dependencies"], *PROJECT["optional-dependencies"]["dev"]])
def test_every_test_dependency_is_pinned(requirement):
    assert re.search(rf"^{re.escape(_name(requirement))}==", PINNED, re.MULTILINE)


def test_every_pin_has_a_hash():
    pins = re.split(r"\n(?=[a-z])", PINNED)[1:]
    assert [pin.splitlines()[0] for pin in pins if "--hash=sha256:" not in pin] == []
