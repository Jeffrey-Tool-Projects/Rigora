"""Shared pieces of the Cubism v3 JSON importers: the format error every
loader raises, the BOM-tolerant JSON reader that maps bad JSON onto it, and the
decorator that does the same for values of the wrong shape."""
from __future__ import annotations

import json
import math
from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import Any


class CubismFormatError(ValueError):
    """Raised when a Cubism JSON file doesn't conform to the v3 schema
    or carries values we can't translate."""


def malformed_as_cubism_error(load: Callable[..., Any]) -> Callable[..., Any]:
    """Make ``load(path, ...)`` raise only :class:`CubismFormatError` for bad content.

    The loaders read hand-edited and third-party files; a missing ``Id``, a null
    or a list where an object belongs must reach the user as a message.
    """
    @wraps(load)
    def checked(path: str | Path, *args: Any, **kwargs: Any) -> Any:
        try:
            return load(path, *args, **kwargs)
        except CubismFormatError:
            raise
        except KeyError as exc:
            raise CubismFormatError(f"{path}: missing {exc}") from exc
        except (TypeError, AttributeError, ValueError, IndexError, OverflowError) as exc:
            raise CubismFormatError(f"{path}: malformed content ({exc})") from exc
    return checked


def _finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"number {text} is not finite")
    return value


def _read_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(path)
    try:
        # utf-8-sig: exports and hand edits that start with a BOM are still Cubism JSON.
        raw = json.loads(path.read_text(encoding="utf-8-sig"),
                         parse_float=_finite, parse_constant=_finite)
    except (ValueError, RecursionError) as exc:   # bad JSON, or bytes that aren't UTF-8
        raise CubismFormatError(f"{path}: malformed JSON ({exc})") from exc
    if not isinstance(raw, dict):
        raise CubismFormatError(f"{path}: expected a JSON object")
    return raw
