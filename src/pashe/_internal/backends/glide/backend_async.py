from __future__ import annotations

import contextlib
import re
import threading
from typing import TYPE_CHECKING, Final, cast, final, override

import glide

from pashe._internal.backends.backend_async import AsyncBackend
from pashe._internal.backends.counters import validate_int64
from pashe._internal.backends.redis.commands import (
    ADD,
    DELETE_IF_EQUALS,
    EXPIRE_IF_EQUALS,
    INCR_WITH_TTL,
    SET_IF_EQUALS,
    milliseconds,
    seconds_left,
)
from pashe._internal.breakers import Breaker, NoOpBreaker
from pashe._internal.checks import validate_type
from pashe.errors import BackendError, EntryTypeError

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Generator, Mapping, Sequence

_GLOB_SPECIAL: Final = re.compile(r"[*?[\]\\]")
_SCAN_PAGE: Final = 1000  # keys per SCAN and per UNLINK: a few dozen KB a round trip
_SCAN_DONE: Final = b"0"
# The kind GLIDE names in an error of the server: "<kind>: ..." or "An error was signalled by the server: - <kind>: ..."
_SERVER_KIND: Final = re.compile(r"(?:An error was signalled by the server: - )?(?P<kind>\w+): ")
# Errors of the server that show a bug of pashe or a refused login: no wait fixes them
_NOT_OUTAGES: Final = frozenset(("ResponseError", "CrossSlot", "NOPERM", "NOAUTH", "WRONGPASS", "AuthenticationFailed"))

type _Client = glide.GlideClient | glide.GlideClusterClient


@final
class AsyncGlideBackend(AsyncBackend):
    """A backend over Redis or Valkey through a client of Valkey GLIDE of its side, of one node or of a cluster.

    The backend creates the client on its first command, or in open, and closes it in close. On a cluster
    GLIDE splits the commands of many keys by node, as pashe needs no atomicity across keys.

    Examples:
        The client connects on the first command, so the backend is made without a server:

        >>> from glide import GlideClientConfiguration, NodeAddress
        >>> from pashe.contrib.glide import AsyncGlideBackend
        >>> backend = AsyncGlideBackend(GlideClientConfiguration([NodeAddress("localhost", 6379)]))
    """

    __slots__ = (
        "_add",
        "_breaker",
        "_client",
        "_configuration",
        "_delete_if_equals",
        "_expire_if_equals",
        "_incr_with_ttl",
        "_lock",
        "_opened",
        "_set_if_equals",
    )

    def __init__(
        self,
        configuration: glide.GlideClientConfiguration | glide.GlideClusterClientConfiguration,
        /,
        *,
        breaker: Breaker | None = None,
    ) -> None:
        """Create a backend that connects with configuration on its first command, or in open.

        Args:
            configuration: of one node or of a cluster; its request_timeout, 250 ms by default, ends a
                command to a Redis that hangs.
            breaker: decides whether a call may reach Redis, such as a CircuitBreaker that skips it for a
                while after it failed several times in a row; NoOpBreaker, which skips none, by default.

        Raises:
            TypeError: an argument is not of the type its annotation names.
        """
        validate_type(
            "configuration", configuration, glide.GlideClientConfiguration | glide.GlideClusterClientConfiguration
        )

        self._configuration = configuration
        self._breaker = NoOpBreaker() if breaker is None else breaker
        self._client: _Client  # set by open
        self._opened = False
        self._lock = threading.Lock()  # held by no await: it guards the choice of one client of two
        # GLIDE types no constructor of a script; each is loaded on the server once and called by its hash
        self._add = glide.Script(ADD)  # type: ignore[no-untyped-call]
        self._delete_if_equals = glide.Script(DELETE_IF_EQUALS)  # type: ignore[no-untyped-call]
        self._expire_if_equals = glide.Script(EXPIRE_IF_EQUALS)  # type: ignore[no-untyped-call]
        self._set_if_equals = glide.Script(SET_IF_EQUALS)  # type: ignore[no-untyped-call]
        self._incr_with_ttl = glide.Script(INCR_WITH_TTL)  # type: ignore[no-untyped-call]

    @override
    async def get(self, key: str, /) -> bytes | None:
        async with self._guarded() as client:
            return await client.get(key)

    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        if not keys:
            return []
        async with self._guarded() as client:
            return await client.mget(list(keys))

    @override
    async def set(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> None:
        async with self._guarded() as client:
            await client.set(key, value, expiry=_expiry(ttl))

    @override
    async def set_many(self, values: Mapping[str, bytes], /, *, ttl: float | None = None) -> None:
        if not values:
            return
        async with self._guarded() as client:
            if isinstance(client, glide.GlideClusterClient):
                cluster_batch = glide.ClusterBatch(is_atomic=False)
                for key, value in values.items():
                    cluster_batch.set(key, value, expiry=_expiry(ttl))
                await client.exec(cluster_batch, raise_on_error=True)
            else:
                batch = glide.Batch(is_atomic=False)
                for key, value in values.items():
                    batch.set(key, value, expiry=_expiry(ttl))
                await client.exec(batch, raise_on_error=True)

    @override
    async def add(
        self,
        key: str,
        value: bytes,
        /,
        *,
        ttl: float | None = None,
    ) -> bool:
        # a script of GLIDE takes text: no number, and "" for no ttl
        expiry = "" if ttl is None else str(milliseconds(ttl))
        async with self._guarded() as client:
            return bool(await client.invoke_script(self._add, keys=[key], args=[value, expiry]))

    @override
    async def delete(self, key: str, /) -> bool:
        async with self._guarded() as client:
            return bool(await client.delete([key]))

    @override
    async def delete_many(self, keys: Sequence[str], /) -> int:
        if not keys:
            return 0
        async with self._guarded() as client:
            return await client.delete(list(keys))

    @override
    async def delete_all(self, start: str = "", /, *, but: str = "") -> int:
        spared = but.encode() if but else None
        # the start as it is, not as a pattern
        match = f"{_GLOB_SPECIAL.sub(r'\\\g<0>', start)}*"

        deleted = 0
        async with self._guarded() as client:
            async for keys in _scanned(client, match):
                page: list[glide.TEncodable] = [key for key in keys if spared is None or not key.startswith(spared)]
                if page:
                    deleted += await client.unlink(page)  # noqa: WPS476 - a page a round trip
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
        validate_int64("glide.by", by)

        async with self._guarded() as client:
            if ttl is None:
                return await client.incrby(key, by)
            answer = await client.invoke_script(self._incr_with_ttl, keys=[key], args=[str(by), str(milliseconds(ttl))])
            return int(answer)  # type: ignore[arg-type]  # INCRBY: an int

    @override
    async def expire(self, key: str, ttl: float, /) -> bool:
        async with self._guarded() as client:
            return await client.pexpire(key, milliseconds(ttl))

    @override
    async def ttl(self, key: str, /) -> float | None:
        async with self._guarded() as client:
            return seconds_left(await client.pttl(key))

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
        async with self._guarded() as client:
            answer = await client.invoke_script(
                self._set_if_equals, keys=[key], args=[value, new_value, "" if ttl is None else str(milliseconds(ttl))]
            )
            return bool(answer)

    @override
    async def delete_if_equals(self, key: str, value: bytes, /) -> bool:
        async with self._guarded() as client:
            return bool(await client.invoke_script(self._delete_if_equals, keys=[key], args=[value]))

    @override
    async def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        async with self._guarded() as client:
            answer = await client.invoke_script(
                self._expire_if_equals, keys=[key], args=[value, str(milliseconds(ttl))]
            )
            return bool(answer)

    @override
    async def ping(self) -> None:
        async with self._guarded() as client:
            await client.ping()

    @override
    async def open(self) -> None:
        """Create the client, which connects, unless it is created already.

        Of two clients that calls create at once, one is kept and the other closed.

        Raises:
            BackendError: the server can't be reached; the next command or open tries again.
        """
        if self._opened:
            return

        with self._breaker.guarding(), _translated_errors():
            if isinstance(self._configuration, glide.GlideClusterClientConfiguration):
                created: _Client = await glide.GlideClusterClient.create(self._configuration)
            else:
                created = await glide.GlideClient.create(self._configuration)

        with self._lock:
            kept = not self._opened
            if kept:
                self._client = created
                self._opened = True
        if not kept:
            await created.close()

    @override
    async def close(self) -> None:
        with self._lock:
            opened = self._opened
            self._opened = False
        if opened:
            await self._client.close()

    @contextlib.asynccontextmanager
    async def _guarded(self) -> AsyncIterator[_Client]:
        """Around every call of Redis: the client, created by the first one; the breaker counts it; errors as pashe's."""
        await self.open()  # one field to read once the client is made
        with self._breaker.guarding(), _translated_errors():
            yield self._client


async def _scanned(client: _Client, match: str) -> AsyncIterator[list[bytes]]:
    """The keys that match, a page at a time: SCAN walks every node of a cluster."""
    # SCAN answers [cursor, keys], which GLIDE types as a list of either
    if isinstance(client, glide.GlideClusterClient):
        cluster_cursor = glide.ClusterScanCursor()  # type: ignore[no-untyped-call]  # GLIDE types it not
        while not cluster_cursor.is_finished():
            cluster_answer = await client.scan(cluster_cursor, match=match, count=_SCAN_PAGE)
            cluster_cursor = cast(glide.ClusterScanCursor, cluster_answer[0])  # noqa: TC006 - unasyncd renames no string
            yield cast("list[bytes]", cluster_answer[1])
        return

    cursor = _SCAN_DONE
    while True:
        answer = await client.scan(cursor, match=match, count=_SCAN_PAGE)
        cursor = cast("bytes", answer[0])
        yield cast("list[bytes]", answer[1])
        if cursor == _SCAN_DONE:
            return


@contextlib.contextmanager
def _translated_errors() -> Generator[None]:
    """The errors of GLIDE raised as those of pashe.

    An outage becomes BackendError, and an answer a caller tells apart becomes its own error; the rest,
    such as a bad argument or a script that fails, shows a bug of pashe and goes up as it is.
    """
    try:
        yield
    except glide.GlideError as error:
        translated = _translated(error)
        if translated is None:
            raise
        raise translated from error


def _expiry(ttl: float | None) -> glide.ExpirySet | None:
    return None if ttl is None else glide.ExpirySet(glide.ExpiryType.MILLSEC, milliseconds(ttl))


def _translated(error: glide.GlideError) -> OverflowError | EntryTypeError | BackendError | None:
    """None: a bug of pashe, raised as it is."""
    msg = f"glide: {error}"
    if "overflow" in msg:
        return OverflowError(msg)
    if "not an integer" in msg or "WRONGTYPE" in msg:
        return EntryTypeError(msg)
    if isinstance(error, (glide.ExecAbortError, glide.ConfigurationError)):
        return None

    signalled = _SERVER_KIND.match(str(error))
    # a client that can't connect or is closed, a timeout, and a server that is busy, loading or a replica
    if signalled is None or signalled["kind"] not in _NOT_OUTAGES:
        return BackendError(msg)
    return None
