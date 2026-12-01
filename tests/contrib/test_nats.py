"""What the bus over NATS does: every near cache on its subject hears every change, and a lost connection drops copies."""

from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING

import nats
import pytest
from nats.aio.client import Client

from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend
from pashe.breakers import CircuitBreaker
from pashe.contrib.nats import AsyncNATSBus
from pashe.errors import BackendError, CircuitOpenError, InvalidOptionsError
from pashe.options import Invalidation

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
            invalidation=Invalidation(AsyncNATSBus(client, subject=subject)),
        )
        for _ in range(2)
    )
    await first.set("k", b"before")
    await _reads(second, b"before")

    await first.set("k", b"after")

    await _reads(second, b"after")
    await first.aclose()
    await second.aclose()


@pytest.mark.nats
async def test_a_bus_listens_to_a_message_sent_once_it_says_so(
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
async def test_a_bus_over_a_closed_client_is_an_outage(client: Client) -> None:
    bus = AsyncNATSBus(client, breaker=CircuitBreaker(failure_threshold=1))
    await client.close()

    with pytest.raises(BackendError):
        await anext(bus.subscribe())
    with pytest.raises(BackendError):
        await bus.publish(["k"])
    with pytest.raises(CircuitOpenError):
        await bus.publish(["k"])


@pytest.mark.parametrize("subject", ["", "a.*", "a.>", "a b"])
def test_a_subject_that_is_not_one_is_refused(subject: str) -> None:
    with pytest.raises(InvalidOptionsError, match="subject is"):
        AsyncNATSBus(Client(), subject=subject)


def test_another_thing_than_a_client_is_refused() -> None:
    with pytest.raises(TypeError, match="client must be"):
        AsyncNATSBus("nats://localhost")  # type: ignore[arg-type]


async def _reads(near: AsyncNearCacheBackend, value: bytes) -> None:
    async with asyncio.timeout(_WAIT):
        while await near.get("k") != value:  # noqa: ASYNC110 - polls what the message changes
            await asyncio.sleep(0.01)
