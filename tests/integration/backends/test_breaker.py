"""The CircuitBreaker of a Redis backend: it opens after failures in a row, skips Redis, and closes once Redis answers."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Never, override

import pytest
import redis.asyncio
from redis import Redis
from redis.exceptions import ResponseError

from pashe import Cache
from pashe.breakers import CircuitBreaker
from pashe.contrib.redis import AsyncRedisBackend, RedisBackend
from pashe.errors import BackendError, CircuitOpenError, EntryTypeError, InvalidOptionsError
from pashe.hooks import CircuitEvent, Hook, LoggingHook
from tests.harness.helpers import Clock, RecordingHook, Source

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


@pytest.fixture
def client(redis_url: str) -> Iterator[Redis]:
    client = Redis.from_url(redis_url, socket_timeout=1)
    yield client
    client.close()


@pytest.mark.redis
def test_failures_in_a_row_open_it_and_then_no_call_reaches_redis(
    client: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    told = _Circuits()
    backend = RedisBackend(client, breaker=CircuitBreaker(max_failures=3, open_for=10, hooks=[told], clock=Clock()))
    reached = _down(monkeypatch, client, redis.ConnectionError("down"))
    for _ in range(3):
        with pytest.raises(BackendError):
            backend.get("k")

    with pytest.raises(CircuitOpenError):
        backend.get("k")

    assert len(reached) == 3
    assert told.circuits == [CircuitEvent(open=True, failures=3)]


@pytest.mark.redis
def test_a_call_after_open_for_tries_redis_and_closes_it_if_redis_answers(
    client: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock, told = Clock(), _Circuits()
    backend = RedisBackend(client, breaker=CircuitBreaker(max_failures=1, open_for=10, hooks=[told], clock=clock))
    _down(monkeypatch, client, redis.ConnectionError("down"))
    with pytest.raises(BackendError):
        backend.get("k")
    monkeypatch.undo()
    clock.now += 10

    backend.get("k")

    assert told.circuits == [CircuitEvent(open=True, failures=1), CircuitEvent(open=False, failures=0)]
    backend.get("k")


@pytest.mark.redis
def test_a_try_that_fails_opens_it_again(client: Redis, monkeypatch: pytest.MonkeyPatch) -> None:
    clock = Clock()
    backend = RedisBackend(client, breaker=CircuitBreaker(max_failures=1, open_for=10, clock=clock))
    reached = _down(monkeypatch, client, redis.ConnectionError("down"))
    with pytest.raises(BackendError):
        backend.get("k")
    clock.now += 10
    with pytest.raises(BackendError):
        backend.get("k")

    with pytest.raises(CircuitOpenError):
        backend.get("k")

    assert len(reached) == 2


@pytest.mark.redis
def test_an_error_redis_answers_tells_it_is_up(client: Redis, monkeypatch: pytest.MonkeyPatch) -> None:
    backend = RedisBackend(client, breaker=CircuitBreaker(max_failures=1, open_for=10, clock=Clock()))
    reached = _down(monkeypatch, client, ResponseError("WRONGTYPE Operation against a key holding the wrong kind"))

    for _ in range(3):
        with pytest.raises(EntryTypeError):
            backend.get("k")

    assert len(reached) == 3


@pytest.mark.redis
def test_a_cached_call_answers_from_the_source_while_it_is_open(client: Redis, monkeypatch: pytest.MonkeyPatch) -> None:
    hook = RecordingHook()
    # before the backend, which keeps the mget of client
    _down(monkeypatch, client, redis.ConnectionError("down"))
    backend = RedisBackend(client, breaker=CircuitBreaker(max_failures=1, open_for=10, clock=Clock()))
    cache = Cache(backend, hooks=[hook])
    source = Source()

    @cache(ttl=60)
    def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    get_user(1)

    user = get_user(1)

    assert user == {"id": 1, "version": 1}
    assert isinstance(hook.errors[-1].error, CircuitOpenError)


@pytest.mark.parametrize(
    ("make", "message"),
    [
        pytest.param(
            lambda: CircuitBreaker(max_failures=0),
            "CircuitBreaker.max_failures is 0",
            id="no-failures-allowed",
        ),
        pytest.param(
            lambda: CircuitBreaker(open_for=0),
            "CircuitBreaker.open_for is 0",
            id="open-for-no-time",
        ),
    ],
)
def test_options_that_cannot_work_are_refused(make: Callable[[], object], message: str) -> None:
    with pytest.raises(InvalidOptionsError, match=message):
        make()


@pytest.mark.redis
async def test_an_async_backend_skips_redis_once_it_is_open(redis_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    client = redis.asyncio.Redis.from_url(redis_url, socket_timeout=1)
    backend = AsyncRedisBackend(client, breaker=CircuitBreaker(max_failures=1, open_for=10, clock=Clock()))

    async def get(_key: str) -> Never:
        msg = "down"
        raise redis.ConnectionError(msg)

    monkeypatch.setattr(client, "get", get)
    with pytest.raises(BackendError):
        await backend.get("k")

    with pytest.raises(CircuitOpenError):
        await backend.get("k")
    await client.aclose()


def test_the_logging_hook_logs_when_it_opens_and_closes(caplog: pytest.LogCaptureFixture) -> None:
    hook = LoggingHook()

    with caplog.at_level(logging.INFO, logger="pashe"):
        hook.on_circuit(CircuitEvent(open=True, failures=5))
        hook.on_circuit(CircuitEvent(open=False, failures=0))

    assert [record.levelno for record in caplog.records] == [logging.WARNING, logging.INFO]
    assert "5 times in a row" in caplog.records[0].getMessage()


def test_a_breaker_knows_no_backend_only_how_calls_ended() -> None:
    clock, told = Clock(), _Circuits()
    breaker = CircuitBreaker(max_failures=2, open_for=10, hooks=[told], clock=clock)
    breaker.on_failure()
    breaker.on_success()
    breaker.on_failure()
    breaker.on_failure()

    with pytest.raises(CircuitOpenError):
        breaker.before_call()

    clock.now += 10
    breaker.before_call()
    with pytest.raises(CircuitOpenError):
        breaker.before_call()
    assert told.circuits == [CircuitEvent(open=True, failures=2)]


def test_a_probe_answered_with_an_error_of_the_server_closes_it(clock: Clock) -> None:
    breaker = _probing(clock)

    answered = EntryTypeError("not an integer")
    with pytest.raises(EntryTypeError), breaker.guarding():
        raise answered

    breaker.before_call()


def test_a_cancelled_probe_lets_the_next_call_try_the_backend(clock: Clock) -> None:
    breaker = _probing(clock)

    with pytest.raises(KeyboardInterrupt), breaker.guarding():
        raise KeyboardInterrupt

    with breaker.guarding():
        pass
    breaker.before_call()


class _Circuits(Hook):
    """A hook that keeps what a breaker tells it."""

    def __init__(self) -> None:
        self.circuits: list[CircuitEvent] = []

    @override
    def on_circuit(self, event: CircuitEvent, /) -> None:
        self.circuits.append(event)


def _down(
    monkeypatch: pytest.MonkeyPatch,
    client: Redis,
    error: Exception,
) -> list[str]:
    """Make every GET and MGET of client fail with error; return the keys of those that reached it."""
    reached: list[str] = []

    def get(*keys: str) -> Never:
        reached.extend(keys)
        raise error

    monkeypatch.setattr(client, "get", get)
    monkeypatch.setattr(client, "mget", get)
    return reached


def _probing(clock: Clock) -> CircuitBreaker:
    """Return a breaker that one failure opened, open_for passed, so the next call is its probe."""
    breaker = CircuitBreaker(max_failures=1, open_for=10, clock=clock)
    down = BackendError("down")
    with pytest.raises(BackendError), breaker.guarding():
        raise down
    clock.now += 10
    return breaker
