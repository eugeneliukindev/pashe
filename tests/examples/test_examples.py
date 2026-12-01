"""Every example of the docs runs: it imports, and the calls of its main pass."""

from __future__ import annotations

import importlib
import importlib.util
import re
from pathlib import Path
from typing import Final

import pytest
import redis

from tests.harness.helpers import call

_ROOT: Final = Path(__file__).parents[2] / "docs"
_EXAMPLES: Final = sorted(path for path in _ROOT.glob("examples/*/*.py") if not path.name.startswith("_"))
_WITHOUT_TIMEOUT: Final = [path for path in _EXAMPLES if 'from_url("' in path.read_text()]
_HAS_ORJSON: Final = importlib.util.find_spec("orjson") is not None  # it has no build for a Python without the GIL
_HAS_TIMEOUT: Final = int(redis.__version__.partition(".")[0]) >= 8  # a client of redis-py before has none

_WITH_OPTION: Final = re.compile(r'^```text title="with (.+)"\n((?:.*\n)+?)```$', re.MULTILINE)
_WITH_TIMELINES: Final = sorted(
    page for page in _ROOT.glob("concepts/**/*.md") if _WITH_OPTION.search(page.read_text())
)
_PAIR: Final = re.compile(
    r'^```text title="without"\n((?:.*\n)+?)```\n\n```text title="with .+"\n((?:.*\n)+?)```$', re.MULTILINE
)
_MOMENT: Final = re.compile(r"^(?:[\d.]+ s)?", re.MULTILINE)
_ANSWER: Final = re.compile(r"<-+ (.+?) -")
_VALUE: Final = re.compile(r"== (.+?)  #|# +raises (\w+)")


@pytest.fixture(autouse=True)
def servers(redis_url: str, memcached_address: tuple[str, int], monkeypatch: pytest.MonkeyPatch) -> None:
    host, port = memcached_address
    monkeypatch.setenv("REDIS_URL", f"{redis_url}?socket_timeout=1")
    monkeypatch.setenv("MEMCACHED_HOST", host)
    monkeypatch.setenv("MEMCACHED_PORT", str(port))


@pytest.mark.redis
@pytest.mark.memcached
@pytest.mark.parametrize("path", _EXAMPLES, ids=lambda path: f"{path.parent.name}/{path.stem}")
async def test_an_example_runs(path: Path) -> None:
    if path.stem.startswith("orjson") and not _HAS_ORJSON:
        pytest.skip("orjson is not installed")
    if path in _WITHOUT_TIMEOUT and not _HAS_TIMEOUT:
        pytest.skip("before redis-py 8 a page tells to pass socket_timeout")
    example = importlib.import_module(".".join(path.relative_to(_ROOT).with_suffix("").parts))

    if hasattr(example, "main"):
        await call(example.main)


@pytest.mark.parametrize("page", _WITH_TIMELINES, ids=lambda page: str(page.relative_to(_ROOT)))
def test_a_timeline_answers_as_the_example_beside_it(page: Path) -> None:
    text = page.read_text()
    examples = [
        _VALUE.findall((_ROOT / "examples" / name).read_text()) for name in re.findall(r'--8<-- "(.+_sync\.use)"', text)
    ]

    for option, timeline in _WITH_OPTION.findall(text):
        head, *rows = timeline.splitlines()
        calls = slice(head.index("@cache"))  # what is left of the cache: who asks
        answers = [answer for row in rows for answer in _ANSWER.findall(row[calls])]

        assert any(
            len(answers) == len(values)
            and all(answer in "".join(value) for answer, value in zip(answers, values, strict=False))
            for values in examples
        ), f"{option} answers {answers}, and no example does"


@pytest.mark.parametrize("page", _WITH_TIMELINES, ids=lambda page: str(page.relative_to(_ROOT)))
def test_timelines_without_and_with_an_option_have_the_same_moments(page: Path) -> None:
    pairs = _PAIR.findall(page.read_text())

    assert pairs
    for without, with_option in pairs:
        assert _MOMENT.findall(without) == _MOMENT.findall(with_option)
