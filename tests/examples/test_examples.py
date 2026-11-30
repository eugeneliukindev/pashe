"""Every example of the docs runs: it imports, and the calls of its main pass."""

from __future__ import annotations

import importlib
import importlib.util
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
