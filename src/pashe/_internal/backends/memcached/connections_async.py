"""The connections of an async backend to memcached: written by hand for each side, as asyncio and sockets differ."""

from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING, Final, Literal, final

from pashe._internal.backends.memcached.protocol import (
    DUMP_KEYS,
    DumpEnd,
    Response,
    parse_dump_line,
    parse_header,
)
from pashe.errors import BackendError

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Sequence

type _Connection = tuple[asyncio.StreamReader, asyncio.StreamWriter]

_BUSY_PAUSE_SECONDS: Final = 0.1
_BUSY_TRIES: Final = 50  # 5 seconds for another dump of the keys to end


@final
class AsyncMemcachedConnections:
    """Connections to one memcached, opened as calls need them and kept for the next ones.

    shortcut: no bound on how many are open, as many as calls run at once; add one if a service
    runs so many that memcached refuses connections.
    """

    __slots__ = ("_closed", "_host", "_idle", "_port", "_timeout")

    def __init__(
        self,
        host: str,
        port: int,
        timeout: float,
    ) -> None:
        self._host = host
        self._port = port
        self._timeout = timeout

        self._idle: list[_Connection] = []
        self._closed = False

    async def send(self, commands: Sequence[bytes]) -> list[Response]:
        """Send commands at once and read a response for each, in their order, within the timeout.

        A memcached that can't be reached, takes longer or fails a command raises BackendError; the
        connection of a call that raised is closed, as a response may be left unread on it.
        """
        reader, writer = self._idle_connection() or await self._open()
        responses: list[Response] = []

        try:  # noqa: WPS229 - the call the except closes the connection of
            async with asyncio.timeout(self._timeout):
                writer.write(b"".join(commands))
                await writer.drain()
                for _ in commands:
                    response, size = parse_header(await reader.readline())  # noqa: WPS476
                    if size is not None:
                        data = await reader.readexactly(size + 2)  # noqa: WPS476 - the value and its \r\n
                        response = Response(code=response.code, flags=response.flags, value=data[:-2])
                    responses.append(response)
        except BaseException as error:
            # a connection left in the middle of a response would read it as the response of the next call
            writer.close()
            # TimeoutError is an OSError
            if isinstance(error, OSError | EOFError):
                msg = f"memcached: {error!r}"
                raise BackendError(msg) from error
            raise

        # a call that ran on as the backend closed keeps nothing open
        if self._closed:
            await _close(writer)
        else:
            self._idle.append((reader, writer))
        return responses

    async def dump_keys(self) -> AsyncIterator[bytes]:
        """Every key the server holds, as it stores it, over a connection of its own: each line within the timeout.

        A server that runs another dump is waited for; one that refuses, or fails, raises BackendError.
        """
        reader, writer = await self._open()
        try:
            async for key in _dumped(reader, writer, line_seconds=self._timeout):
                yield key
        except OSError as error:
            msg = f"memcached: {error!r}"
            raise BackendError(msg) from error
        finally:
            await _close(writer)

    async def close(self) -> None:
        """Close every connection; one a call still holds closes as the call ends."""
        self._closed = True
        while self._idle:
            _, writer = self._idle.pop()
            await _close(writer)

    def _idle_connection(self) -> _Connection | None:
        """An idle connection memcached still keeps open; one it closed, as on a restart, is dropped."""
        while self._idle:
            reader, writer = self._idle.pop()
            if not reader.at_eof() and not writer.is_closing():
                return reader, writer
            writer.close()
        return None

    async def _open(self) -> _Connection:
        try:
            async with asyncio.timeout(self._timeout):
                return await asyncio.open_connection(self._host, self._port)
        except OSError as error:
            msg = f"memcached: can't connect to {self._host}:{self._port}: {error!r}"
            raise BackendError(msg) from error


async def _dumped(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    *,
    line_seconds: float,
) -> AsyncIterator[bytes]:
    """The keys of a dump, asked anew while the server runs another; each line read within line_seconds."""
    for _ in range(_BUSY_TRIES):
        writer.write(DUMP_KEYS)
        async for parsed in _parsed_lines(reader, line_seconds=line_seconds):
            if parsed is DumpEnd.BUSY:
                break
            yield parsed
        else:
            return
        await asyncio.sleep(_BUSY_PAUSE_SECONDS)  # noqa: WPS476 - the server runs one dump at a time
    msg = "memcached: another dump of its keys ran past 5 seconds"
    raise BackendError(msg)


async def _parsed_lines(
    reader: asyncio.StreamReader, *, line_seconds: float
) -> AsyncIterator[bytes | Literal[DumpEnd.BUSY]]:
    """The keys of one dump, or BUSY alone, until its end."""
    while True:
        async with asyncio.timeout(line_seconds):
            parsed = parse_dump_line(await reader.readline())  # noqa: WPS476 - a line at a time
        if parsed is DumpEnd.END:
            return
        if parsed:
            yield parsed


async def _close(writer: asyncio.StreamWriter) -> None:
    writer.close()
    with contextlib.suppress(OSError):
        await writer.wait_closed()
