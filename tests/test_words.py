"""The words of the core: a verb the dictionary of contributing.md names under "Not" names no function of it."""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Final

_SOURCE: Final = Path(__file__).parents[1] / "src" / "pashe"
# the glue: a backend, a bus, a CDN or a protocol keeps the words of the system it speaks to
_GLUE: Final = (
    "contrib",
    "_internal/cdn",
    "backends",
)
_NOT: Final = re.compile(
    r"_?a?(find|read|fetch|lookup|put|write|store|keep|save|forget|remove|reload|revalidate|take|pack|unpack|check|"
    r"listen|follow|hear|flush|evict|connect|init|shutdown)(_|$)"
)


def test_the_core_names_no_function_by_a_word_of_the_column_not() -> None:
    found = [
        f"{path.relative_to(_SOURCE)}:{node.lineno} {node.name}"
        for path in sorted(_SOURCE.rglob("*.py"))
        if not any(part in path.as_posix() for part in _GLUE)
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and _NOT.match(node.name)
    ]

    assert found == []
