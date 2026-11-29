"""Every example of the docs imports, and the calls it shows run."""

from __future__ import annotations

import ast
import importlib
import importlib.util
import inspect
import socket
from pathlib import Path
from typing import Final

import pytest
import redis
from tests.harness.helpers import call

from pashe import AsyncCache, AsyncLocks, AsyncRateLimiter, Cache, Locks, RateLimiter

_ROOT = Path(__file__).parent
_EXAMPLES = sorted(
    path
    for path in _ROOT.glob("*/*.py")
    if not path.name.startswith(("test_", "_"))
    # orjson has no build for a Python without the GIL, so the tests run there without it
    and (path.stem.partition("_")[0] != "orjson" or importlib.util.find_spec("orjson") is not None)
)
# Their calls reach Redis at the address the page gives: they import, and the type checkers read the calls.
_REACH_REDIS = frozenset(
    ("backends/cluster_sync", "backends/cluster_async", "index/quick_start_sync", "index/quick_start_async")
)
# redis-py 8 gives a client a socket_timeout of 5 seconds, so the examples leave it out; the backend
# refuses a client of an older one without it
_NO_DEFAULT_TIMEOUT: Final = int(redis.__version__.partition(".")[0]) < 8
_OPTION_MODULES = ("pashe.options", "pashe.ratelimit")  # whose classes an example of every option spells out
_OPTIONS = sorted(
    _ROOT.glob("*/*_options_*.py")
)  # the "Every option" block of a page: a call of a cache with all it takes


def _name(path: Path) -> str:
    return f"{path.parent.name}/{path.stem}"


def _served(path: Path) -> bool:
    """Whether the backend of the example is a server, whose address the environment gives, as in production."""
    return 'os.environ["REDIS_URL"]' in (text := path.read_text()) or 'os.environ["MEMCACHED_HOST"]' in text


@pytest.mark.parametrize("path", [path for path in _EXAMPLES if not _served(path)], ids=_name)
def test_an_example_imports(path: Path) -> None:
    if _NO_DEFAULT_TIMEOUT and ".from_url(" in (text := path.read_text()) and "socket_timeout" not in text:
        pytest.skip("before redis-py 8 a client has no timeout: the page tells to pass socket_timeout")
    module = f"examples.{path.parent.name}.{path.stem}"

    importlib.import_module(module)


@pytest.mark.parametrize(
    "path",
    [
        path
        for path in _EXAMPLES
        if "def main(" in path.read_text() and _name(path) not in _REACH_REDIS and not _served(path)
    ],
    ids=_name,
)
async def test_the_calls_of_an_example_run(path: Path) -> None:
    example = importlib.import_module(f"examples.{path.parent.name}.{path.stem}")

    await call(example.main)


@pytest.mark.parametrize("path", [path for path in _EXAMPLES if _served(path)], ids=_name)
async def test_an_example_over_a_server_runs(
    path: Path,
    *,
    redis_url: str,
    memcached_address: tuple[str, int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    host, port = memcached_address
    monkeypatch.setenv("REDIS_URL", redis_url)
    monkeypatch.setenv("MEMCACHED_HOST", host)
    monkeypatch.setenv("MEMCACHED_PORT", str(port))
    with redis.Redis.from_url(redis_url) as admin:  # the entries an example before left
        admin.flushdb()
    with socket.create_connection(memcached_address) as admin:
        admin.sendall(b"flush_all\r\n")
        assert admin.recv(16) == b"OK\r\n"

    example = importlib.import_module(f"examples.{path.parent.name}.{path.stem}")
    if hasattr(example, "main"):
        await call(example.main)


@pytest.mark.parametrize("path", _OPTIONS, ids=_name)
def test_an_example_of_every_option_passes_every_option(path: Path) -> None:
    example = importlib.import_module(f"examples.{path.parent.name}.{path.stem}")
    is_async = path.stem.endswith("_async")
    classes = {  # the name an example gives each object of pashe it calls
        "cache": AsyncCache if is_async else Cache,
        "locks": AsyncLocks if is_async else Locks,
        "limiter": AsyncRateLimiter if is_async else RateLimiter,
    }
    shown: dict[str, tuple[object, int, set[str | None]]] = {}
    for node in ast.walk(ast.parse(path.read_text())):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id == "cache":
            called: object = classes["cache"].__call__
        elif (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in classes
        ):
            called = getattr(classes[node.func.value.id], node.func.attr)
        elif (
            isinstance(node.func, ast.Name)
            and getattr(getattr(example, node.func.id, None), "__module__", None) in _OPTION_MODULES
        ):
            called = getattr(example, node.func.id)
        else:
            continue
        shown[ast.unparse(node.func)] = (called, len(node.args), {keyword.arg for keyword in node.keywords})

    assert shown
    for name, (called, positional, named) in shown.items():
        parameters = [
            parameter.name
            for parameter in inspect.signature(called).parameters.values()  # type: ignore[arg-type]  # a function or a class
            if parameter.name not in {"self", "cls"}
        ]
        assert {*parameters[:positional], *named} == set(parameters), name  # the first by position, the rest by name
