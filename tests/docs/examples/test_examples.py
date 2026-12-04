"""Every example of the docs runs: it imports, the calls of its main pass, and so do the lines a page shows after it."""

from __future__ import annotations

import ast
import importlib
import importlib.util
import inspect
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import pytest
import redis
import redis.asyncio

from tests.harness.helpers import call

if TYPE_CHECKING:
    from collections.abc import Callable

_ROOT: Final = Path(__file__).parents[3] / "docs"
_EXAMPLES: Final = sorted(path for path in _ROOT.glob("examples/*/*.py") if not path.name.startswith("_"))
_WITHOUT_TIMEOUT: Final = [path for path in _EXAMPLES if 'from_url("' in path.read_text()]
_HAS_ORJSON: Final = importlib.util.find_spec("orjson") is not None  # it has no build for a Python without the GIL
_HAS_GLIDE: Final = importlib.util.find_spec("glide") is not None  # no build for Python 3.15 nor one without the GIL
_HAS_TIMEOUT: Final = int(redis.__version__.partition(".")[0]) >= 8  # a client of redis-py before has none

# a tab of a diagram with an option, as === "with while_revalidate=30" and its Mermaid block
_WITH_OPTION: Final = re.compile(r'^=== "with (.+)"\n\n    ```mermaid\n((?:.*\n)+?)    ```$', re.MULTILINE)
_WITH_TIMELINES: Final = sorted(
    page for page in _ROOT.glob("concepts/**/*.md") if _WITH_OPTION.search(page.read_text())
)
_HIGHLIGHTED: Final = re.compile(
    r'^([ \t]*)```python[^\n]*hl_lines="([^"]+)"[^\n]*\n(.*?)^\1```', re.MULTILINE | re.DOTALL
)
_WITH_HIGHLIGHTS: Final = sorted(page for page in _ROOT.rglob("*.md") if _HIGHLIGHTED.search(page.read_text()))
_PAIR: Final = re.compile(
    r'^=== "with .+"\n\n    ```mermaid\n((?:.*\n)+?)    ```\n\n=== "without"\n\n    ```mermaid\n((?:.*\n)+?)    ```$',
    re.MULTILINE,
)
# the second a moment where the answer changes is at, as Note over code,db: 60 s, ttl=60 ends
_MOMENT: Final = re.compile(r"^\s*Note over \w+,\w+: ([\d.]+) s, ", re.MULTILINE)
# what the cache answers whoever asks, without the time it starts with or the words after it, as "70 s, 40, at once"
_ANSWER: Final = re.compile(r"^\s*cache-->>\w+: (?:[\d.]+ s, )?(.+?)(?:, [a-z][a-z ]*)?$", re.MULTILINE)
_VALUE: Final = re.compile(r"== (.+?)  #|# +raises (\w+)")
_RAISES: Final = re.compile(r"# +raises (\w+)")
# what the lines cannot be as they run one after another in one module, a moment later or another process: the rest of
# the file is read, not run
_NOT_RUN_FROM: Final = re.compile(r"^# (?:.*(?:later|at once)|process [2-9])$", re.MULTILINE)


@pytest.fixture
def servers(redis_url: str, memcached_address: tuple[str, int], monkeypatch: pytest.MonkeyPatch) -> None:
    host, port = memcached_address
    monkeypatch.setenv("REDIS_URL", f"{redis_url}?socket_timeout=1")
    monkeypatch.setenv("MEMCACHED_HOST", host)
    monkeypatch.setenv("MEMCACHED_PORT", str(port))
    # a page shows the Redis of a reader, on localhost: its lines run against the one of the tests
    for client in (redis.Redis, redis.asyncio.Redis):
        monkeypatch.setattr(client, "from_url", _to_test_redis(client.from_url, redis_url))
    # the sync and the async page of an example share their keys, such as the counts of a rate limit
    with redis.Redis.from_url(redis_url) as server:
        server.flushdb()


def _to_test_redis[C](from_url: Callable[..., C], redis_url: str) -> Callable[..., C]:
    def to_test_redis(url: str, **options: Any) -> C:
        options.setdefault("socket_timeout", 1)
        return from_url(url.replace("redis://localhost:6379", redis_url.removesuffix("/0"), 1), **options)

    return to_test_redis


@pytest.mark.redis
@pytest.mark.memcached
@pytest.mark.usefixtures("servers")
@pytest.mark.parametrize("path", [pytest.param(path, id=f"{path.parent.name}/{path.stem}") for path in _EXAMPLES])
async def test_an_example_runs(path: Path) -> None:
    if path.stem.startswith("orjson") and not _HAS_ORJSON:
        pytest.skip("orjson is not installed")
    if path.stem.startswith("glide") and not _HAS_GLIDE:
        pytest.skip("GLIDE is not installed")
    if path in _WITHOUT_TIMEOUT and not _HAS_TIMEOUT:
        pytest.skip("before redis-py 8 a page tells to pass socket_timeout")
    example = importlib.import_module(".".join(path.relative_to(_ROOT).with_suffix("").parts))

    if hasattr(example, "main"):
        await call(example.main)
    use = path.with_suffix(".use")
    if use.exists():
        await _run_shown_lines(use.name, use.read_text(), vars(example))


@pytest.mark.parametrize("page", [pytest.param(page, id=str(page.relative_to(_ROOT))) for page in _WITH_TIMELINES])
def test_a_timeline_answers_as_the_example_beside_it(page: Path) -> None:
    text = page.read_text()
    examples = [
        _VALUE.findall((_ROOT / "examples" / name).read_text()) for name in re.findall(r'--8<-- "(.+_sync\.use)"', text)
    ]

    for option, diagram in _WITH_OPTION.findall(text):
        answers = _ANSWER.findall(diagram)

        assert any(
            len(answers) == len(values)
            and all(answer in "".join(value) for answer, value in zip(answers, values, strict=False))
            for values in examples
        ), f"{option} answers {answers}, and no example does"


@pytest.mark.parametrize("page", [pytest.param(page, id=str(page.relative_to(_ROOT))) for page in _WITH_TIMELINES])
def test_a_diagram_with_an_option_keeps_the_moments_of_the_one_without_it(page: Path) -> None:
    """The option adds a moment of its own, such as where its window ends; it moves none of the others."""
    pairs = _PAIR.findall(page.read_text())

    assert pairs
    for with_option, without in pairs:
        assert set(_MOMENT.findall(without)) <= set(_MOMENT.findall(with_option))


@pytest.mark.parametrize("page", [pytest.param(page, id=str(page.relative_to(_ROOT))) for page in _WITH_HIGHLIGHTS])
def test_a_highlighted_line_is_one_a_reader_sees(page: Path) -> None:
    """hl_lines counts the lines of the files an example includes: one edit of a file moves them."""
    for found in _HIGHLIGHTED.finditer(page.read_text()):
        indent, numbers, body = found.groups()
        lines = _included_lines(body, indent)
        folded = next((index for index, line in enumerate(lines) if line.strip() == "# endregion"), -1)
        for part in numbers.split():
            first, _, last = part.partition("-")
            for number in range(int(first), int(last or first) + 1):
                line = lines[number - 1] if number <= len(lines) else ""
                # fold.js keeps an import of pashe in sight above the fold; the rest of the region is folded
                seen = number > folded + 1 or "pashe" in line
                assert line.strip(), f"{page.name}: line {number} of hl_lines is empty"
                assert seen, f"{page.name}: line {number} of hl_lines is folded: {line!r}"


def _included_lines(body: str, indent: str) -> list[str]:
    """The lines of a block as the page shows them, each --8<-- replaced by the file it names."""
    lines: list[str] = []
    for raw in body.splitlines():
        line = raw.removeprefix(indent)
        included = re.fullmatch(r'--8<-- "([^"]+)"', line.strip())
        if included is None:
            lines.append(line)
            continue
        name = included[1]
        path = _ROOT / "examples" / name if (_ROOT / "examples" / name).exists() else _ROOT.parent / name
        lines += path.read_text().rstrip("\n").splitlines()
    return lines


async def _run_shown_lines(name: str, text: str, namespace: dict[str, Any]) -> None:
    """Run what a page shows below an example, as a reader would in its module: each statement, awaited on the async side.

    A statement whose comment says ``raises NotFoundError``, on its last line or on that of its decorator, must raise it.
    """
    shown = _NOT_RUN_FROM.split(text, maxsplit=1)[0]
    lines = text.splitlines()
    for statement in ast.parse(shown).body:
        code = compile(ast.Module([statement], type_ignores=[]), name, "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        # on its last line, or on the line of its decorator, which raises as the function is decorated
        first = min([statement.lineno, *(decorator.lineno for decorator in getattr(statement, "decorator_list", []))])
        raises = _RAISES.search(lines[statement.end_lineno - 1]) or _RAISES.search(lines[first - 1])  # type: ignore[operator]  # a statement has an end
        try:
            ran = eval(code, namespace)  # noqa: S307 - the docs of this repository
            if inspect.isawaitable(ran):
                await ran
        except Exception as error:
            if raises is None or raises[1] not in {kind.__name__ for kind in type(error).__mro__}:
                raise
        else:
            assert raises is None, f"{name}:{statement.lineno} raises nothing, and its comment says {raises}"
