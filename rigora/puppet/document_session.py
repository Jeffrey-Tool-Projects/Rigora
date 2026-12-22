"""Qt-free authored document history, save points and stale-result detection.

A snapshot shares every record (drawable, motion, parameter, …) that did not
change since the previous one, so a step costs what the edit touched rather
than the whole rig. That is safe because snapshots are never handed out:
restoring one copies it into the live document.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field, fields, is_dataclass
from itertools import chain
from pathlib import Path
import sys
from uuid import uuid4

from rigora.puppet.document import PuppetDocument
from rigora.puppet.document_io import save_puppet

EDIT_LABEL = "Edit document"
"""The history label of an edit nobody named."""
_CACHE_PREFIX = "_np_"
_SCALARS = frozenset({int, float, str, bytes, bool, type(None)})


def authored_copy(document: PuppetDocument | None) -> PuppetDocument | None:
    """Copy authored fields without the runtime's disposable numpy caches."""
    return _copy_authored(document)


def _copy_authored(value):
    """``deepcopy`` for authored data: immutable values are shared and lists of
    numbers or points are copied in one step, which is what a rig mostly holds."""
    kind = type(value)
    if kind in _SCALARS:
        return value
    if kind is list:
        return list(value) if _holds_only_scalars(value) else [_copy_authored(v) for v in value]
    if kind is tuple:
        return value if _SCALARS.issuperset(map(type, value)) \
            else tuple(_copy_authored(v) for v in value)
    if kind is dict:
        return {key: _copy_authored(item) for key, item in value.items()
                if not _is_cache(key)}
    if is_dataclass(value):
        copy = object.__new__(kind)
        vars(copy).update({name: _copy_authored(item) for name, item in vars(value).items()
                           if not _is_cache(name)})
        return copy
    return deepcopy(value)


def _is_cache(name: object) -> bool:
    return isinstance(name, str) and name.startswith(_CACHE_PREFIX)


def _holds_only_scalars(values: list) -> bool:
    """True for a flat list of scalars or of tuples of scalars (vertices, UVs)."""
    kinds = set(map(type, values))
    if kinds <= _SCALARS:
        return True
    return kinds == {tuple} and _SCALARS.issuperset(map(type, chain.from_iterable(values)))


def documents_equal(left: PuppetDocument | None, right: PuppetDocument | None) -> bool:
    """Compare authored fields without copying geometry on each dirty check."""
    if left is None or right is None:
        return left is right
    for item in fields(left):
        a, b = getattr(left, item.name), getattr(right, item.name)
        if item.name != "drawables":
            if a != b:
                return False
        elif len(a) != len(b) or any(not _drawable_equal(x, y) for x, y in zip(a, b, strict=True)):
            return False
    return True


def _drawable_equal(left, right) -> bool:
    for item in fields(left):
        a, b = getattr(left, item.name), getattr(right, item.name)
        if item.name == "vertex_morphs":
            a, b = (_authored_morphs(value) for value in (a, b))
        if a != b:
            return False
    return True


def _authored_morphs(morphs):
    if morphs is None:
        return None
    return [{key: value for key, value in morph.items() if not key.startswith("_np_")}
            for morph in morphs]


@dataclass(frozen=True)
class Revision:
    document_id: str
    number: int


@dataclass
class EditState:
    document: PuppetDocument
    selection: str | None
    label: str = ""
    sizes: dict[int, int] = field(default_factory=dict)
    """Bytes held per record, keyed by ``id``; valid while this state keeps the
    record alive. A record shared by several states has one entry."""


def _snapshot_document(
    document: PuppetDocument, base: EditState | None,
) -> tuple[PuppetDocument, dict[int, int]]:
    """An authored copy of ``document`` that reuses equal records of ``base``."""
    copy = object.__new__(type(document))
    sizes: dict[int, int] = {}
    known = base.sizes if base is not None else {}

    def keep(record):
        sizes[id(record)] = known.get(id(record)) or _memory_size(record)
        return record

    for item in fields(document):
        value = getattr(document, item.name)
        previous = getattr(base.document, item.name) if base is not None else None
        if isinstance(value, list):
            value = [keep(record) for record in _share_records(value, previous or [])]
        elif isinstance(value, dict):       # texture bytes and display names are immutable
            value = {key: keep(entry) for key, entry in value.items()}
        else:
            value = _copy_authored(value)
        setattr(copy, item.name, value)
    return copy, sizes


def _share_records(records: list, previous: list) -> list:
    """Copies of ``records``, except that an equal record of ``previous`` at the
    same place, counted from either end, is used as it is. That covers edits,
    insertions and removals."""
    shift = len(previous) - len(records)
    shared = []
    for index, record in enumerate(records):
        for candidate in {index, index + shift}:
            if 0 <= candidate < len(previous) and _records_equal(record, previous[candidate]):
                shared.append(previous[candidate])
                break
        else:
            shared.append(_copy_authored(record))
    return shared


def _records_equal(left, right) -> bool:
    if hasattr(left, "vertex_morphs") and type(left) is type(right):
        return _drawable_equal(left, right)
    return left == right


def _memory_size(value: object) -> int:
    size = sys.getsizeof(value)
    if is_dataclass(value) and not isinstance(value, type):
        return size + sum(_memory_size(getattr(value, f.name)) for f in fields(value))
    if isinstance(value, dict):
        return size + sum(_memory_size(k) + _memory_size(v) for k, v in value.items())
    if isinstance(value, list) and _holds_only_scalars(value):
        size += sum(map(sys.getsizeof, value))
        if value and type(value[0]) is tuple:
            size += sum(map(sys.getsizeof, chain.from_iterable(value)))
        return size
    if isinstance(value, (list, tuple)):
        return size + sum(_memory_size(item) for item in value)
    return size


class DocumentSession:
    """One document's authored state; playback values belong to the canvas.

    Edits may use ``transaction`` or call ``checkpoint`` after a completed
    gesture. Snapshots share texture bytes and unchanged records. History
    is bounded by both count and retained bytes; an oversized edit remains
    dirty and saveable even when its undo state cannot fit the budget.
    """

    def __init__(self, *, max_history_bytes: int = 128 * 1024 * 1024,
                 max_history_steps: int = 100) -> None:
        if max_history_bytes < 0 or max_history_steps < 0:
            raise ValueError("History limits must be nonnegative")
        self.max_history_bytes = max_history_bytes
        self.max_history_steps = max_history_steps
        self.document: PuppetDocument | None = None
        self.path: Path | None = None
        self.selection: str | None = None
        self._identity = uuid4().hex
        self._revision = 0
        self._saved: PuppetDocument | None = None
        self.saved_revision: Revision | None = None
        self._current: EditState | None = None
        self._undo: list[EditState] = []
        self._redo: list[EditState] = []
        self._transaction_depth = 0

    @property
    def revision(self) -> Revision:
        return Revision(self._identity, self._revision)

    @property
    def dirty(self) -> bool:
        return self.document is not None and not documents_equal(self.document, self._saved)

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    @property
    def history_bytes(self) -> int:
        """Bytes the undo and redo steps hold; a shared record counts once."""
        sizes: dict[int, int] = {}
        for state in (*self._undo, *self._redo):
            sizes.update(state.sizes)
        return sum(sizes.values())

    def bind(self, document: PuppetDocument | None, *, path: str | Path | None = None,
             saved: bool = False) -> None:
        if self._transaction_depth:
            raise RuntimeError("Cannot replace a document during an edit transaction")
        self.document = document
        self.path = Path(path).resolve() if path is not None else None
        self.selection = None
        self._identity = uuid4().hex
        self._revision = 0
        self._saved = authored_copy(document) if saved else None
        self.saved_revision = self.revision if saved else None
        self._current = None        # nothing of the previous document is shared
        self._current = self._snapshot()
        self._undo.clear()
        self._redo.clear()

    def _snapshot(self, label: str = "", *, base: EditState | None = None) -> EditState | None:
        """The live document as a history step; ``base`` is the step it most likely
        resembles (the current one unless given)."""
        if self.document is None:
            return None
        document, sizes = _snapshot_document(self.document, base or self._current)
        return EditState(document, self.selection, label, sizes)

    def select(self, selection: str | None) -> None:
        self.selection = selection
        if self._current is not None:
            self._current.selection = selection

    def checkpoint(self, label: str) -> bool:
        if self._transaction_depth or self.document is None:
            return False
        if self._current is not None and documents_equal(self.document, self._current.document):
            self._current.selection = self.selection
            return False
        if self._current is not None:
            self._current.label = label
            self._undo.append(self._current)
        self._redo.clear()
        self._current = self._snapshot(label)
        self._revision += 1
        self._trim_history()
        return True

    def _trim_history(self) -> None:
        while (len(self._undo) + len(self._redo) > self.max_history_steps
               or self.history_bytes > self.max_history_bytes):
            if self._undo:
                self._undo.pop(0)
            elif self._redo:
                self._redo.pop(0)
            else:
                break

    def _restore(self, state: EditState) -> None:
        restored = authored_copy(state.document)
        if self.document is None:
            self.document = restored
        else:
            for item in fields(restored):
                setattr(self.document, item.name, getattr(restored, item.name))
        self.selection = state.selection
        self._current = self._snapshot(state.label, base=state)

    def undo(self) -> bool:
        if self._transaction_depth:
            raise RuntimeError("Finish the active gesture before undo")
        self.checkpoint(EDIT_LABEL)
        if not self._undo:
            return False
        self._redo.append(self._snapshot())
        self._restore(self._undo.pop())
        self._revision += 1
        self._trim_history()
        return True

    def redo(self) -> bool:
        if self._transaction_depth:
            raise RuntimeError("Finish the active gesture before redo")
        self.checkpoint(EDIT_LABEL)
        if not self._redo:
            return False
        self._undo.append(self._snapshot())
        self._restore(self._redo.pop())
        self._revision += 1
        self._trim_history()
        return True

    @contextmanager
    def transaction(self, label: str) -> Iterator[PuppetDocument]:
        if self.document is None:
            raise ValueError("Load a document before editing")
        before = self._snapshot()
        previous_current = self._current
        self._transaction_depth += 1
        try:
            yield self.document   # NOSONAR - the checkpoint below is for a finished edit only
        except BaseException:
            self._restore(before)
            self._current = previous_current
            raise
        finally:
            self._transaction_depth -= 1
        self.checkpoint(label)

    def save(self, path: str | Path | None = None) -> None:
        destination = Path(path).resolve() if path is not None else self.path
        if self.document is None or destination is None:
            raise ValueError("Choose a destination for the document")
        self.checkpoint(EDIT_LABEL)
        save_puppet(self.document, destination)
        self.mark_saved(destination)

    def mark_saved(self, path: str | Path) -> None:
        self.path = Path(path).resolve()
        self._saved = authored_copy(self.document)
        self.saved_revision = self.revision

    def accepts(self, revision: Revision) -> bool:
        """Reject results after replacement, edits, undo, or uncommitted edits."""
        expected = self._current.document if self._current is not None else None
        return self.revision == revision and documents_equal(self.document, expected)
