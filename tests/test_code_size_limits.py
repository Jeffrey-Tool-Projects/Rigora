"""Size limits of the package and its scripts that ruff cannot express: length and positional parameters."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAX_LINES = 80
MAX_POSITIONAL = 7


def _functions():
    for path in sorted(path for name in ("rigora", "scripts")
                       for path in (ROOT / name).rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                yield f"{path.relative_to(ROOT).as_posix()}:{node.lineno} {node.name}", node


def _lines(node: ast.AST) -> int:
    return node.end_lineno - node.lineno + 1


def _positional(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    names = [arg.arg for arg in (*node.args.posonlyargs, *node.args.args)]
    return len(names) - (names[:1] in (["self"], ["cls"]))


@pytest.mark.parametrize("measure,limit", [(_lines, MAX_LINES), (_positional, MAX_POSITIONAL)])
def test_functions_stay_within_the_limits(measure, limit):
    over = [f"{where}: {measure(node)}" for where, node in _functions() if measure(node) > limit]
    assert over == []
