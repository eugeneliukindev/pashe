from __future__ import annotations

import gc
import inspect
import sqlite3
import sys
import tempfile
import types
from typing import TYPE_CHECKING, Any

import prometheus_client
import pytest
import redis
import redis.asyncio
import sqlalchemy

from pashe import AsyncCache, Cache
from pashe.backends import AsyncSQLiteBackend, SQLiteBackend

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path
    from types import ModuleType


@pytest.fixture(autouse=True)
async def fresh_examples(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> AsyncIterator[None]:
    """Make every test import the examples anew, so their caches start empty, and close what they opened."""
    monkeypatch.setenv("CACHE_SECRET", "a secret of sixteen bytes or more")  # what PickleCodec of a page reads
    # an example keeps its SQLite file in the temporary directory, which every process of a machine
    # shares: a test gets one of its own, so no file outlives it
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.chdir(tmp_path)  # an example opens its database by a plain name
    for name in [name for name in sys.modules if name.startswith("examples.")]:
        monkeypatch.delitem(sys.modules, name)
    # the hook of Prometheus registers its metrics in the global registry, which a page of each side
    # fills again: the collectors a test adds go after it. The registry lists them only privately.
    registry = prometheus_client.REGISTRY
    collectors = set(registry._collector_to_names)  # noqa: SLF001

    yield

    for collector in set(registry._collector_to_names) - collectors:  # noqa: SLF001
        registry.unregister(collector)

    examples = [module for name, module in sys.modules.items() if name.startswith("examples.")]
    # the caches first: a cache closes its backend, such as the file of SQLite
    for cache in _held(examples, Cache | AsyncCache):
        await _close(cache)
    # then what locks, a rate limiter or a page open and do not own; a second close does nothing
    opened = (
        SQLiteBackend | AsyncSQLiteBackend | redis.Redis | redis.asyncio.Redis | sqlite3.Connection | sqlalchemy.Engine
    )
    for resource in _held(examples, opened):
        await _close(resource)
    for module in examples:  # what a page opens apart from a cache, such as the stand-ins of the shop
        close = getattr(module, "close", None)
        if callable(close):
            closing = close()
            if inspect.isawaitable(closing):
                await closing


def _held(examples: list[ModuleType], kind: type[Any] | types.UnionType) -> list[Any]:
    """What of kind the objects of the examples hold, such as the backend inside Locks(SQLiteBackend(...))."""
    found: dict[int, Any] = {}
    seen: set[int] = set()
    # not through a module, a class or a function: they lead to every object of the process
    pending: list[Any] = [value for module in examples for value in vars(module).values() if not _opaque(value)]
    while pending:
        value = pending.pop()
        if id(value) in seen:
            continue
        seen.add(id(value))
        if isinstance(value, kind):
            found[id(value)] = value
        pending.extend(referent for referent in gc.get_referents(value) if not _opaque(referent))
    return list(found.values())


def _opaque(value: object) -> bool:
    return isinstance(value, types.ModuleType | type | types.FunctionType | types.BuiltinFunctionType)


async def _close(resource: Any) -> None:
    if isinstance(resource, sqlalchemy.Engine):
        resource.dispose()
        return
    closing = resource.aclose() if isinstance(resource, redis.asyncio.Redis) else resource.close()
    if inspect.isawaitable(closing):
        await closing
