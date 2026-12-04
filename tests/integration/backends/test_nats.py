"""What the bus over NATS does: every near cache on its subject hears every change, and a lost connection drops copies."""

from __future__ import annotations

import asyncio
import contextlib
import urllib.parse
from typing import TYPE_CHECKING

import nats
import nats.errors
import pytest
from nats.aio.client import Client

from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.breakers import CircuitBreaker
from pashe.contrib.nats import AsyncNATSBus
from pashe.errors import BackendError, CircuitOpenError, InvalidOptionsError
from pashe.options import Backoff

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

_WAIT = 5  # seconds a message may take through NATS


@pytest.fixture
async def client(nats_url: str) -> AsyncIterator[Client]:
    connected = await nats.connect(nats_url)
    yield connected
    await connected.close()


@pytest.mark.nats
async def test_a_bus_drops_the_copies_of_other_processes(client: Client, key_prefix: str) -> None:
    shared, subject = AsyncMemoryBackend(), key_prefix.rstrip(":")
    first, second = (
        AsyncNearCacheBackend(
            AsyncMemoryBackend(),
            shared,
            local_ttl=600,
            bus=AsyncNATSBus(client, subject=subject),
        )
        for _ in range(2)
    )
    await first.set("k", b"before")
    await _reads(second, b"before")
    # a copy now: only the bus can tell second of the next write
    await _copies(second, shared)

    await first.set("k", b"after")

    await _reads(second, b"after")
    await first.close()
    await second.close()


@pytest.mark.nats
async def test_a_bus_receives_a_message_sent_once_it_says_so(
    nats_url: str,
    client: Client,
    key_prefix: str,
) -> None:
    subject = key_prefix.rstrip(":")
    keys = [f"{index}:{'x' * 1000}" for index in range(2000)]  # more than a message of NATS takes
    heard: list[str] = []

    async with contextlib.aclosing(AsyncNATSBus(client, subject=subject).subscribe()) as stream:
        first = await anext(stream)
        async with await nats.connect(nats_url) as other:
            await AsyncNATSBus(other, subject=subject).publish(keys)
            async with asyncio.timeout(_WAIT):
                while len(heard) < len(keys):
                    heard.extend(await anext(stream) or [])  # type: ignore[arg-type, truthy-iterable]  # extend widens it

    assert first is None
    assert heard == keys


@pytest.mark.nats
async def test_a_bus_whose_client_reconnected_is_lost_and_its_copies_go(client: Client, key_prefix: str) -> None:
    async with contextlib.aclosing(AsyncNATSBus(client, subject=key_prefix.rstrip(":")).subscribe()) as stream:
        await anext(stream)
        client.stats["reconnects"] += 1

        with pytest.raises(BackendError):
            await anext(stream)


@pytest.mark.nats
async def test_a_bus_whose_connection_breaks_is_lost_until_it_is_back(nats_url: str, key_prefix: str) -> None:
    shared, wire = AsyncMemoryBackend(), _Wire(nats_url)
    async with await asyncio.start_server(wire.carry, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        client = await nats.connect(f"nats://127.0.0.1:{port}", reconnect_time_wait=0.05, max_reconnect_attempts=-1)
        bus = AsyncNATSBus(client, subject=key_prefix.rstrip(":"))
        near = AsyncNearCacheBackend(
            AsyncMemoryBackend(),
            shared,
            local_ttl=600,
            bus=bus,
            resubscribe=Backoff(first=0.05, longest=0.1),
        )
        await shared.set("k", b"old")
        await _copies(near, shared)

        wire.cut()
        await shared.set("k", b"new")  # its message is lost

        await _reads(near, b"new")
        await _copies(near, shared)
        await near.close()
        await client.close()


@pytest.mark.nats
async def test_a_subject_nats_refuses_is_no_outage(client: Client) -> None:
    bus = AsyncNATSBus(client)
    bus._subject = "a b"  # noqa: SLF001 - as one a bug let through

    with pytest.raises(nats.errors.BadSubjectError):
        await anext(bus.subscribe())


@pytest.mark.nats
async def test_a_bus_over_a_closed_client_is_an_outage(client: Client) -> None:
    bus = AsyncNATSBus(client, breaker=CircuitBreaker(max_failures=1))
    await client.close()

    with pytest.raises(BackendError):
        await anext(bus.subscribe())
    with pytest.raises(BackendError):
        await bus.publish(["k"])
    with pytest.raises(CircuitOpenError):
        await bus.publish(["k"])


@pytest.mark.parametrize(
    "subject",
    [
        pytest.param("", id="empty"),
        pytest.param("a.*", id="wildcard-of-one-token"),
        pytest.param("a.>", id="wildcard-of-the-rest"),
        pytest.param("a b", id="with-a-space"),
    ],
)
def test_a_subject_that_is_not_one_is_refused(subject: str) -> None:
    with pytest.raises(InvalidOptionsError, match="subject is"):
        AsyncNATSBus(Client(), subject=subject)


async def _reads(near: AsyncNearCacheBackend, value: bytes) -> None:
    async with asyncio.timeout(_WAIT):
        while await near.get("k") != value:  # noqa: ASYNC110 - polls what the message changes
            await asyncio.sleep(0.01)


async def _copies(near: AsyncNearCacheBackend, shared: AsyncMemoryBackend) -> None:
    """Wait until near answers with a copy, past what shared has."""
    async with asyncio.timeout(_WAIT):
        while True:
            read = await near.get("k")
            await shared.set("k", b"" if read is None else read + b"+")
            if await near.get("k") == read:
                return
            await asyncio.sleep(0.01)


class _Wire:
    """A TCP proxy to NATS whose connections are cut as by a network that fails."""

    def __init__(self, url: str) -> None:
        self._address = urllib.parse.urlsplit(url)
        self._writers: list[asyncio.StreamWriter] = []

    async def carry(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        upstream_reader, upstream_writer = await asyncio.open_connection(self._address.hostname, self._address.port)
        self._writers += [writer, upstream_writer]
        await asyncio.gather(_pump(reader, upstream_writer), _pump(upstream_reader, writer))

    def cut(self) -> None:
        for writer in self._writers:
            writer.transport.abort()
        self._writers.clear()


async def _pump(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    with contextlib.suppress(OSError):
        while data := await reader.read(65536):
            writer.write(data)
    writer.close()
