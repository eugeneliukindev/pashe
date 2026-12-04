"""What the memcached backend does past the contract every backend passes: keys, TTLs and failures."""

from __future__ import annotations

import asyncio
import socket
import socketserver
import sys
import threading
import time
from typing import TYPE_CHECKING, override

import pytest

from pashe.backends import AsyncMemcachedBackend
from pashe.errors import BackendError, EntryTooLargeError
from tests.harness.helpers import open_sockets

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

_DAY = 24 * 3600


@pytest.fixture
async def backend(memcached_address: tuple[str, int]) -> AsyncIterator[AsyncMemcachedBackend]:
    """A backend over the memcached of this test process, closed however the test ends."""
    host, port = memcached_address
    created = AsyncMemcachedBackend(host, port=port)
    yield created
    await created.close()


@pytest.fixture
def silent_port() -> Iterator[int]:
    """A port that takes connections and never answers, as a memcached that hangs."""
    with socket.socket() as listening:
        listening.bind(("127.0.0.1", 0))
        listening.listen()
        yield listening.getsockname()[1]


@pytest.fixture
def hanging_up_port() -> Iterator[int]:
    """A port whose server closes every connection after its first answer."""
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), _AnswersOnceThenHangsUp) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server.server_address[1]
        server.shutdown()


@pytest.fixture
def no_crawler_port() -> Iterator[int]:
    """A port whose server refuses to list its keys, as a memcached run with -o no_lru_crawler."""
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), _RefusesToListKeys) as server:
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server.server_address[1]
        server.shutdown()


@pytest.fixture
def trickling_port() -> Iterator[int]:
    """A port whose server takes 0.05 s for each byte of an answer."""
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), _AnswersByTheByte) as server:
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server.server_address[1]
        server.shutdown()


@pytest.mark.memcached
async def test_a_key_longer_than_memcached_takes_is_kept(backend: AsyncMemcachedBackend, key_prefix: str) -> None:
    long_key = key_prefix + "k" * 300
    await backend.set(long_key, b"1")
    await backend.set(long_key + "other", b"2")

    found = await backend.get_many([long_key, long_key + "other"])

    assert found == [b"1", b"2"]


@pytest.mark.memcached
async def test_delete_all_tells_a_long_key_by_its_start(backend: AsyncMemcachedBackend, key_prefix: str) -> None:
    kept, gone = f"{key_prefix}keep:" + "x" * 300, f"{key_prefix}drop:" + "x" * 300
    await backend.set_many({kept: b"1", gone: b"2"})

    deleted = await backend.delete_all(f"{key_prefix}drop:")

    assert deleted == 1
    assert await backend.get_many([kept, gone]) == [b"1", None]


async def test_delete_all_over_a_memcached_that_lists_no_keys_raises_backend_error(no_crawler_port: int) -> None:
    backend = AsyncMemcachedBackend("127.0.0.1", port=no_crawler_port, timeout=1)

    with pytest.raises(BackendError, match="can't list its keys: ERROR"):
        await backend.delete_all()

    await backend.close()


@pytest.mark.memcached
async def test_a_ttl_past_30_days_holds_as_long(backend: AsyncMemcachedBackend, key_prefix: str) -> None:
    # memcached reads it as a Unix time
    await backend.set(f"{key_prefix}k", b"1", ttl=40 * _DAY)

    left = await backend.ttl(f"{key_prefix}k")
    assert left is not None
    # the clock of memcached ticks whole seconds, up to one behind
    assert 39 * _DAY < left <= 40 * _DAY + 2


async def test_a_memcached_that_can_not_be_reached_raises_backend_error() -> None:
    backend = AsyncMemcachedBackend("127.0.0.1", port=_free_port())

    with pytest.raises(BackendError, match="can't connect"):
        await backend.ping()
    await backend.close()


async def test_a_memcached_that_does_not_answer_raises_backend_error_in_time(silent_port: int) -> None:
    backend = AsyncMemcachedBackend("127.0.0.1", port=silent_port, timeout=0.1)

    with pytest.raises(BackendError):
        async with asyncio.timeout(5):
            await backend.get("k")
    await backend.close()


@pytest.mark.memcached
async def test_a_value_too_large_raises_value_too_large_error_and_the_next_call_works(
    backend: AsyncMemcachedBackend,
    key_prefix: str,
) -> None:
    with pytest.raises(EntryTooLargeError):
        await backend.set(f"{key_prefix}big", b"x" * 2_000_000)

    await backend.set(f"{key_prefix}small", b"1")
    assert await backend.get(f"{key_prefix}small") == b"1"


async def test_a_connection_memcached_closed_is_not_taken_again(hanging_up_port: int) -> None:
    backend = AsyncMemcachedBackend("127.0.0.1", port=hanging_up_port)
    await backend.ping()
    # the server closes the connection meanwhile, as memcached does on a restart
    await asyncio.sleep(0.1)

    await backend.ping()

    await backend.close()


@pytest.mark.memcached
@pytest.mark.skipif(sys.platform != "linux", reason="counts the open sockets of the process in /proc")
async def test_a_call_after_close_leaves_no_socket_open(memcached_address: tuple[str, int]) -> None:
    host, port = memcached_address
    before = open_sockets()
    backend = AsyncMemcachedBackend(host, port=port)
    await backend.close()

    await backend.ping()

    assert open_sockets() == before


async def test_the_timeout_bounds_a_whole_call_however_its_answer_trickles(trickling_port: int) -> None:
    backend = AsyncMemcachedBackend("127.0.0.1", port=trickling_port, timeout=0.2)
    started = time.monotonic()

    with pytest.raises(BackendError):
        await backend.get("k")

    assert time.monotonic() - started < 0.5
    await backend.close()


class _AnswersOnceThenHangsUp(socketserver.StreamRequestHandler):
    """A memcached that answers one mn on a connection and closes it, as one that restarted."""

    @override
    def handle(self) -> None:
        self.rfile.readline()
        self.wfile.write(b"MN\r\n")


class _RefusesToListKeys(socketserver.StreamRequestHandler):
    """A memcached run with -o no_lru_crawler: it answers an error to a dump of its keys."""

    @override
    def handle(self) -> None:
        self.rfile.readline()
        self.wfile.write(b"ERROR\r\n")


class _AnswersByTheByte(socketserver.StreamRequestHandler):
    """A memcached that answers a byte at a time: each byte in time, the whole answer late."""

    @override
    def handle(self) -> None:
        self.rfile.readline()
        for byte in b"VA 5 \r\nhello\r\n":
            self.wfile.write(bytes([byte]))
            self.wfile.flush()
            time.sleep(0.05)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    return port
