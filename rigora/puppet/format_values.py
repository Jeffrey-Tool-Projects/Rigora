"""Shared scalar validation and JSON encoding for the puppet format."""
from __future__ import annotations

import json
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any


class PuppetFormatError(ValueError):
    """Raised when a ``.puppet`` archive doesn't conform to the v1 schema."""


# What reading a damaged archive can raise besides PuppetFormatError. The parsers are
# strict but not exhaustive (a manifest that is a list, a non-numeric size, a truncated
# pair), and zipfile reports damage as zlib.error, EOFError, NotImplementedError (an
# unknown compression method) or RuntimeError (an encrypted entry). A RecursionError
# from nested JSON is a RuntimeError too.
DAMAGED_ARCHIVE_ERRORS = (
    KeyError, TypeError, AttributeError, ValueError, IndexError, OverflowError,
    RuntimeError, EOFError, zlib.error, zipfile.BadZipFile)


@contextmanager
def damage_as_format_error(what: str) -> Iterator[None]:
    """Report every structural fault as :class:`PuppetFormatError`, which callers handle."""
    try:
        yield
    except PuppetFormatError:
        raise
    except DAMAGED_ARCHIVE_ERRORS as exc:
        raise PuppetFormatError(f"malformed puppet archive{what}: {exc}") from exc


def member_path(directory: str, name: str) -> str:
    """Archive path of a named JSON member. ``zipfile`` stores a backslash as a slash
    on Windows and as itself elsewhere; writing a slash makes both read the same."""
    return f"{directory}{name}.json".replace("\\", "/")


def _require_keys(raw: dict, keys: tuple[str, ...], label: str) -> None:
    missing = [k for k in keys if k not in raw]
    if missing:
        raise PuppetFormatError(f"{label} missing required keys: {missing}")


def _optional_str(raw: dict, key: str, label: str) -> str | None:
    value = raw.get(key)
    if value is not None and not isinstance(value, str):
        raise PuppetFormatError(f"{label}: {key!r} must be a string or null, got {value!r}")
    return value


def _require_list(manifest: dict, key: str) -> list:
    val = manifest.get(key)
    if not isinstance(val, list):
        raise PuppetFormatError(f"manifest key {key!r} must be a list")
    return val


def _xy(raw: Any) -> tuple[float, float]:
    if not isinstance(raw, list) or len(raw) != 2:
        raise PuppetFormatError(f"expected [x, y] pair, got {raw!r}")
    return (float(raw[0]), float(raw[1]))


def _dumps(payload: dict) -> bytes:
    """Stable, human-readable JSON for git diffs. A NaN or infinity is an error here,
    because the loader would refuse the saved file."""
    try:
        text = json.dumps(payload, indent=2, sort_keys=False, ensure_ascii=False,
                          allow_nan=False)
    except ValueError as exc:
        raise ValueError(f"the puppet holds a number that cannot be saved ({exc})") from exc
    return text.encode("utf-8")


def _parameter_name(entry: Any, label: str) -> str:
    if not isinstance(entry, dict):
        raise PuppetFormatError(f"{label} must be a dict")
    param = entry.get("parameter")
    if not isinstance(param, str) or not param:
        raise PuppetFormatError(f"{label} missing 'parameter'")
    return param


MAX_CANVAS_SIDE = 65_536


def _parse_size(raw: Any) -> tuple[int, int]:
    if not isinstance(raw, list) or len(raw) != 2:
        raise PuppetFormatError(f"size must be [w, h], got {raw!r}")
    width, height = int(raw[0]), int(raw[1])
    if not (1 <= width <= MAX_CANVAS_SIDE and 1 <= height <= MAX_CANVAS_SIDE):
        raise PuppetFormatError(
            f"size {width}x{height} is outside 1..{MAX_CANVAS_SIDE} pixels per side")
    return (width, height)
