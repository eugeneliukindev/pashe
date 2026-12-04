"""The connections of a sync backend to memcached: written by hand for each side, as asyncio and sockets differ."""

from __future__ import annotations

import socket
import threading
import time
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
    from collections.abc import Iterator, Sequence

_CHUNK_BYTES: Final = 65536
_LINE_END: Final = b"\r\n"
_DUMP_LINE_END: Final = b"\n"  # a line of a dump of the keys ends with \n alone
_BUSY_PAUSE_SECONDS: Final = 0.1
_BUSY_TRIES: Final = 50  # 5 seconds for another dump of the keys to end


@final
class MemcachedConnections:
    """Connections to one memcached, opened as calls need them and kept for the next ones.

    shortcut: no bound on how many are open, as many as threads call at once; add one if a service
    runs so many that memcached refuses connections.
    """

    __slots__ = ("_closed", "_host", "_idle", "_lock", "_port", "_timeout")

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
        self._lock = threading.Lock()
        self._closed = False

    def send(self, commands: Sequence[bytes]) -> list[Response]:
        """Send commands at once and read a response for each, in their order, within the timeout.

        The timeout bounds the whole call, as on the async side. A memcached that can't be reached,
        takes longer or fails a command raises BackendError; the connection of a call that raised
        is closed, as a response may be left unread on it.
        """
        deadline = time.monotonic() + self._timeout
        stream = self._idle_connection() or self._open()
        responses: list[Response] = []

        try:  # noqa: WPS229 - the call the except closes the connection of
            stream.send(b"".join(commands), deadline)
            for _ in commands:
                response, size = parse_header(stream.read_line(deadline))
                if size is not None:
                    data = stream.read_exactly(size + 2, deadline)
                    response = Response(code=response.code, flags=response.flags, value=data[:-2])
                responses.append(response)
        except BaseException as error:
            # a connection left in the middle of a response would read it as the response of the next call
            stream.close()
            # TimeoutError is an OSError
            if isinstance(error, OSError | EOFError):
                msg = f"memcached: {error!r}"
                raise BackendError(msg) from error
            raise

        with self._lock:
            if not self._closed:
                self._idle.append(stream)
                return responses
        # a call that ran on as the backend closed keeps nothing open
        stream.close()
        return responses

    def dump_keys(self) -> Iterator[bytes]:
        """Every key the server holds, as it stores it, over a connection of its own: each line within the timeout.

        A server that runs another dump is waited for; one that refuses, or fails, raises BackendError.
        """
        stream = self._open()
        try:
            yield from _dumped(stream, line_seconds=self._timeout)
        except (OSError, EOFError) as error:
            msg = f"memcached: {error!r}"
            raise BackendError(msg) from error
        finally:
            stream.close()

    def close(self) -> None:
        """Close every connection; one a call still holds closes as the call ends."""
        with self._lock:
            self._closed = True
            idle = self._idle
            self._idle = []

        for stream in idle:
            stream.close()

    def _idle_connection(self) -> _Connection | None:
        """An idle connection memcached still keeps open; one it closed, as on a restart, is dropped."""
        with self._lock:
            while self._idle:
                stream = self._idle.pop()
                if stream.is_idle():
                    return stream
                stream.close()
        return None

    def _open(self) -> _Connection:
        try:
            sock = socket.create_connection((self._host, self._port), timeout=self._timeout)
        except OSError as error:
            msg = f"memcached: can't connect to {self._host}:{self._port}: {error!r}"
            raise BackendError(msg) from error
        return _Connection(sock)


@final
class _Connection:
    """A socket and what it read past the last response, each send and read bounded by one deadline."""

    __slots__ = ("_buffer", "_sock")

    def __init__(self, sock: socket.socket) -> None:
        self._sock = sock
        self._buffer = bytearray()

    def send(self, data: bytes, deadline: float) -> None:
        self._sock.settimeout(_left(deadline))
        self._sock.sendall(data)

    def read_line(self, deadline: float, *, line_end: bytes = _LINE_END) -> bytes:
        """A line with its line end; EOFError if the connection closes before its end."""
        end = self._buffer.find(line_end)
        while end == -1:
            self._fill(deadline)
            end = self._buffer.find(line_end)
        return self._take(end + len(line_end))

    def read_exactly(self, size: int, deadline: float) -> bytes:
        """Size bytes; EOFError if the connection closes before them."""
        while len(self._buffer) < size:
            self._fill(deadline)
        return self._take(size)

    def is_idle(self) -> bool:
        """Whether the socket is open with nothing to read: a closed one reads b"" at once, a desync reads bytes."""
        if self._buffer:
            return False

        self._sock.settimeout(0)
        try:
            self._sock.recv(1, socket.MSG_PEEK)
        except BlockingIOError:
            return True
        except OSError:
            return False
        return False

    def close(self) -> None:
        self._sock.close()

    def _fill(self, deadline: float) -> None:
        self._sock.settimeout(_left(deadline))
        chunk = self._sock.recv(_CHUNK_BYTES)
        if not chunk:
            msg = "the connection closed in the middle of a response"
            raise EOFError(msg)
        self._buffer += chunk

    def _take(self, size: int) -> bytes:
        taken = bytes(self._buffer[:size])
        self._buffer = self._buffer[size:]
        return taken


def _dumped(stream: _Connection, *, line_seconds: float) -> Iterator[bytes]:
    """The keys of a dump, asked anew while the server runs another; each line read within line_seconds."""
    for _ in range(_BUSY_TRIES):
        stream.send(DUMP_KEYS, time.monotonic() + line_seconds)
        for parsed in _parsed_lines(stream, line_seconds=line_seconds):
            if parsed is DumpEnd.BUSY:
                break
            yield parsed
        else:
            return
        time.sleep(_BUSY_PAUSE_SECONDS)  # the server runs one dump at a time
    msg = "memcached: another dump of its keys ran past 5 seconds"
    raise BackendError(msg)


def _parsed_lines(stream: _Connection, *, line_seconds: float) -> Iterator[bytes | Literal[DumpEnd.BUSY]]:
    """The keys of one dump, or BUSY alone, until its end."""
    while True:
        parsed = parse_dump_line(stream.read_line(time.monotonic() + line_seconds, line_end=_DUMP_LINE_END))
        if parsed is DumpEnd.END:
            return
        if parsed:
            yield parsed


def _left(deadline: float) -> float:
    """The seconds left until deadline: none left is a timeout, before the call waits at all."""
    left = deadline - time.monotonic()
    if left <= 0:
        msg = "took longer than the timeout"
        raise TimeoutError(msg)
    return left
