# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportUnknownParameterType=false
# redis-py is typed in part: what its untyped methods return is unknown to pyright, as to mypy.
# pyright: reportUnusedImport=false
# The sync side keeps the import of redis.asyncio, which it does not use; ruff checks unused imports.
# mypy: disable-error-code="unused-awaitable"
# A command queued on a pipeline returns the pipeline; execute runs them all.
from __future__ import annotations

import contextlib
import re
from typing import TYPE_CHECKING, Final, final, override

# The classes of redis-py by their full names, as a reader of the docs finds them. The sync side keeps
# this import too: redis loads its asyncio package whatever is imported.
import redis.asyncio.cluster  # noqa: WPS301 - it names redis.asyncio and its cluster too

from pashe._internal.backends.backend_async import AsyncBackend
from pashe._internal.backends.counters import validate_int64
from pashe._internal.backends.redis.clients import adisconnect_cluster_pools, translated_errors, validate_client
from pashe._internal.backends.redis.commands import (
    ADD,
    DELETE_IF_EQUALS,
    EXPIRE_IF_EQUALS,
    INCR_WITH_TTL,
    SET_IF_EQUALS,
    milliseconds,
    px,
    seconds_left,
)
from pashe._internal.breakers import Breaker, NoOpBreaker
from pashe._internal.checks import validate_type

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence


_GLOB_SPECIAL: Final = re.compile(r"[*?[\]\\]")
_SCAN_PAGE: Final = 1000  # keys per SCAN and per UNLINK: a few dozen KB a round trip


@final
class AsyncRedisBackend(AsyncBackend):
    """A backend over Redis or Valkey through a redis-py client of its side, of one node or of a cluster.

    ``redis.Redis`` or ``redis.cluster.RedisCluster`` for sync code, their ``redis.asyncio``
    twins for async. pashe.contrib.redis shows how to make one.

    On a cluster every command but those of many keys reaches the one node of its key; the
    commands of many keys are split by node, as pashe needs no atomicity across keys.

    Examples:
        The client connects on its first command, so the backend is made without a server:

        >>> import redis
        >>> from pashe.breakers import CircuitBreaker
        >>> from pashe.contrib.redis import AsyncRedisBackend
        >>> backend = AsyncRedisBackend(
        ...     redis.asyncio.Redis.from_url("redis://localhost:6379/0", socket_timeout=1), breaker=CircuitBreaker()
        ... )

        A client that decodes the answers to str is refused at once, as the backend stores bytes:

        >>> AsyncRedisBackend(redis.asyncio.Redis(decode_responses=True, socket_timeout=1))
        Traceback (most recent call last):
        ...
        pashe.errors.InvalidOptionsError: redis: a backend needs a client without decode_responses: it stores bytes
    """

    __slots__ = (
        "_add",
        "_breaker",
        "_client",
        "_delete_if_equals",
        "_expire_if_equals",
        "_get_many",
        "_incr_with_ttl",
        "_set_if_equals",
    )

    def __init__(
        self, client: redis.asyncio.Redis | redis.asyncio.cluster.RedisCluster, /, *, breaker: Breaker | None = None
    ) -> None:
        """Create a backend over client; the backend closes it.

        Args:
            client: a redis-py client of the side of the backend, of one node or of a cluster,
                without decode_responses, as a backend stores bytes, and with socket_timeout, so a
                Redis that hangs fails a call instead of holding it.
            breaker: decides whether a call may reach Redis, such as a CircuitBreaker that skips it for a
                while after it failed several times in a row; NoOpBreaker, which skips none, by default.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: client has decode_responses on, or no socket_timeout.
        """
        validate_type("client", client, redis.asyncio.Redis | redis.asyncio.cluster.RedisCluster)
        validate_client(client)

        self._client = client
        self._breaker = NoOpBreaker() if breaker is None else breaker

        # a cluster refuses MGET across slots; mget_nonatomic sends one MGET per node instead
        self._get_many = (
            client.mget_nonatomic if isinstance(client, redis.asyncio.cluster.RedisCluster) else client.mget
        )

        self._add = client.register_script(ADD)
        self._delete_if_equals = client.register_script(DELETE_IF_EQUALS)
        self._expire_if_equals = client.register_script(EXPIRE_IF_EQUALS)
        self._set_if_equals = client.register_script(SET_IF_EQUALS)
        self._incr_with_ttl = client.register_script(INCR_WITH_TTL)

    @override
    async def get(self, key: str, /) -> bytes | None:
        with self._guarded():
            return await self._client.get(key)  # type: ignore[return-value]  # bytes: decode_responses is off

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        if not keys:
            return []
        with self._guarded():
            return await self._get_many(keys)  # type: ignore[return-value]

    @override
    async def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        with self._guarded():
            await self._client.set(key, value, px=px(ttl))

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        if not values:
            return
        with self._guarded():
            pipeline = self._client.pipeline(transaction=False)
            for key, value in values.items():
                pipeline.set(key, value, px=px(ttl))
            await pipeline.execute()

    @override
    async def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        with self._guarded():
            return bool(await self._add(keys=[key], args=[value, px(ttl) or ""]))

    @override
    async def delete(self, key: str, /) -> bool:
        with self._guarded():
            return bool(await self._client.delete(key))

    @override
    async def delete_many(self, keys: Sequence[str], /) -> int:
        if not keys:
            return 0
        with self._guarded():
            return await self._client.delete(*keys)

    @override
    async def delete_all(self, start: str = "", /, *, but: str = "") -> int:
        spared = but.encode() if but else None
        # the start as it is, not as a pattern
        escaped = _GLOB_SPECIAL.sub(r"\\\g<0>", start)
        match = f"{escaped}*"

        deleted = 0
        page: list[bytes] = []
        with self._guarded():
            # SCAN walks every node of a cluster; UNLINK splits a page by slot and frees it in the background
            async for key in self._client.scan_iter(match=match, count=_SCAN_PAGE):
                if spared is None or not key.startswith(spared):
                    page.append(key)
                if len(page) == _SCAN_PAGE:
                    deleted += await self._client.unlink(*page)
                    page.clear()
            if page:
                deleted += await self._client.unlink(*page)
        return deleted

    @override
    async def incr(
        self,
        key: str,
        by: int,
        /,
        *,
        ttl: float | None = None,
    ) -> int:
        validate_int64("redis.by", by)

        with self._guarded():
            if ttl is None:
                return await self._client.incrby(key, by)
            return await self._incr_with_ttl(keys=[key], args=[by, milliseconds(ttl)])  # type: ignore[no-any-return]  # INCRBY: an int

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        with self._guarded():
            return await self._client.pexpire(key, milliseconds(ttl))

    @override
    async def ttl(self, key: str, /) -> float | None:
        with self._guarded():
            return seconds_left(await self._client.pttl(key))

    @override
    async def set_if_equals(
        self,
        key: str,
        value: bytes,
        new_value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        with self._guarded():
            return bool(await self._set_if_equals(keys=[key], args=[value, new_value, px(ttl) or ""]))

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        with self._guarded():
            return bool(await self._delete_if_equals(keys=[key], args=[value]))

    @override
    async def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        with self._guarded():
            return bool(await self._expire_if_equals(keys=[key], args=[value, milliseconds(ttl)]))

    @override
    async def ping(self) -> None:
        with self._guarded():
            await self._client.ping()

    @override
    async def open(self) -> None:
        """Do nothing: redis-py connects on the first command."""

    @override
    async def close(self) -> None:
        await self._client.aclose()
        await adisconnect_cluster_pools(self._client)

    @contextlib.contextmanager
    def _guarded(self) -> Generator[None]:
        """Around every call of Redis: the breaker counts it, and its errors become those of pashe."""
        with self._breaker.guarding(), translated_errors():
            yield
