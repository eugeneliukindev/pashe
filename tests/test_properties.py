"""Properties of the pure parts of pashe: what holds for every input, not only for the examples of the other tests."""

from __future__ import annotations

import contextlib
import itertools
import math

import pytest
from hypothesis import assume, given, strategies

from pashe import RateLimiter
from pashe._internal.backoff import Backoff, Retries
from pashe._internal.cache.entry import Entry, EntryKind
from pashe._internal.keys.template import canonical
from pashe._internal.web.headers import has_matching_etag, parse_if_none_match
from pashe.backends import MemoryBackend
from pashe.errors import CodecError, RateLimitedError
from pashe.ratelimit import RateLimitState, SlidingWindow
from tests.harness.helpers import Clock

_INT64 = strategies.integers(-(2**63), 2**63 - 1)
_SECONDS = strategies.floats(0.001, 1e6, allow_nan=False, allow_infinity=False)
_NOW = strategies.floats(0, 1e10, allow_nan=False, allow_infinity=False)
_ENTRIES = strategies.builds(
    Entry,
    stale_at=strategies.floats(allow_nan=False),
    load_seconds=strategies.floats(0, 1e6, width=32),  # kept as a 32-bit float: a load takes no longer
    kind=strategies.sampled_from(EntryKind),
    compressed=strategies.booleans(),
    type_fingerprint=strategies.integers(0, 2**64 - 1),
    payload=strategies.binary(),
)


_VERSIONS = strategies.lists(_INT64, max_size=4).map(tuple)
_OPERATIONS = strategies.lists(
    strategies.tuples(strategies.sampled_from(["set", "get", "delete", "lock"]), strategies.sampled_from("abcdef")),
    max_size=60,
)


@given(_ENTRIES, _VERSIONS)
def test_an_entry_reads_back_as_it_was_stored(entry: Entry, versions: tuple[int, ...]) -> None:
    assert Entry.from_bytes(entry.to_bytes(versions)) == (entry, versions)


def test_the_bytes_of_an_entry_are_the_format_in_backends() -> None:
    """After the release these bytes lie in backends: they change only together with the version, the first byte."""
    entry = Entry(
        stale_at=1764000300.0,
        load_seconds=0.25,
        kind=EntryKind.RESULT,
        compressed=True,
        type_fingerprint=0x9687DFB8C0CE3423,
        payload=b"{}",
    )

    raw = entry.to_bytes((856716400446000000, 3045112904115639552))

    assert raw.hex(" ") == (
        "01 41 da 49 20 8b 00 00 00 3e 80 00 00 02 96 87 df b8 c0 ce 34 23 00 02 "
        "0b e3 ab 06 f1 d5 cb 80 2a 42 6a 0d 76 c5 55 00 7b 7d"
    )


@given(strategies.binary())
def test_bytes_from_the_backend_are_an_entry_or_a_codec_error(raw: bytes) -> None:
    with contextlib.suppress(CodecError):
        Entry.from_bytes(raw)


@given(strategies.integers(1, 20), _SECONDS, _NOW, strategies.integers(1, 40))
def test_what_is_left_of_a_sliding_limit_stays_within_it(
    calls: int,
    per: float,
    now: float,
    made: int,
) -> None:
    clock = Clock()
    clock.now = now
    limiter = RateLimiter(MemoryBackend(), clock=clock)
    limit = SlidingWindow(calls=calls, per=per)

    states: list[RateLimitState | None] = []
    for _ in range(made):
        with contextlib.suppress(RateLimitedError):
            states.append(limiter.count(limit, "api"))

    assert states
    assert all(state is not None and 0 <= state.remaining <= calls for state in states)
    assert all(state is not None and 0 < state.reset_after_seconds <= per for state in states)


@given(
    strategies.integers(1, 20),
    _SECONDS,
    _NOW,
    strategies.integers(0, 40),
    strategies.lists(strategies.integers(1, 20), min_size=1, max_size=40),
)
def test_a_refused_call_waits_a_finite_time_that_is_not_negative(
    calls: int,
    per: float,
    now: float,
    before: int,
    costs: list[int],
) -> None:
    assume(all(cost <= calls for cost in costs))
    clock = Clock()
    clock.now = now
    limiter = RateLimiter(MemoryBackend(), clock=clock)
    limit = SlidingWindow(calls=calls, per=per)
    # the last window, which the sliding one still overlaps
    for _ in range(before):
        with contextlib.suppress(RateLimitedError):
            limiter.count(limit, "api")
    clock.now += per

    waits = []
    # calls of different costs: one may not fit in the window the others left
    for cost in costs:
        try:
            limiter.count(limit, "api", cost=cost)
        except RateLimitedError as refused:
            waits.append(refused.retry_after_seconds)

    assert all(wait >= 0 for wait in waits)
    assert all(math.isfinite(wait) for wait in waits)


@given(
    strategies.integers(1, 20), _SECONDS, _NOW, strategies.lists(strategies.integers(1, 20), min_size=1, max_size=40)
)
def test_a_call_made_after_its_retry_after_passes(
    calls: int,
    per: float,
    now: float,
    costs: list[int],
) -> None:
    assume(all(cost <= calls for cost in costs))
    clock = Clock()
    clock.now = now
    limiter = RateLimiter(MemoryBackend(clock=clock), clock=clock)
    limit = SlidingWindow(calls=calls, per=per)

    waits = []
    for cost in costs:
        try:
            limiter.count(limit, "api", cost=cost)
        except RateLimitedError as refused:
            waits.append(refused.retry_after_seconds)
            clock.now += refused.retry_after_seconds
            limiter.count(limit, "api", cost=cost)

    assert all(wait > 0 for wait in waits)


@given(
    strategies.text(
        alphabet=strategies.characters(blacklist_characters=",", blacklist_categories=["Zs", "Cc"]), min_size=1
    )
)
def test_if_none_match_names_the_tag_it_was_given(digest: str) -> None:
    tag = f'"{digest}"'
    assert has_matching_etag(parse_if_none_match(tag), tag)
    assert has_matching_etag(parse_if_none_match(f"W/{tag}"), tag)
    assert has_matching_etag(parse_if_none_match(f'"other", {tag}'), tag)


@given(
    strategies.dictionaries(
        strategies.text(), strategies.integers() | strategies.text() | strategies.booleans() | strategies.none()
    )
)
def test_equal_values_give_one_canonical_form(values: dict[str, object]) -> None:
    reversed_order = dict(reversed(values.items()))
    assert canonical(values) == canonical(reversed_order)
    assert canonical(set(values)) == canonical(set(reversed_order))


@pytest.mark.parametrize("raw", [b"", b"\x02", b"\x01" + bytes(19)])
def test_a_cut_or_older_entry_is_a_codec_error(raw: bytes) -> None:
    with pytest.raises(CodecError):
        Entry.from_bytes(raw)


def test_a_bus_waits_longer_while_redis_keeps_failing_and_starts_over_after_a_calm() -> None:
    clock = Clock()
    backoff = Retries(Backoff(), clock)

    waits = []
    for _ in range(8):
        waits.append(backoff.next_delay())
        clock.now += 1
    clock.now += 600
    after_calm = backoff.next_delay()

    assert all(earlier <= later * 2 for earlier, later in itertools.pairwise(waits))
    assert 0.5 <= waits[0] <= 1
    assert max(waits) <= 30
    assert waits[-1] >= 15
    assert after_calm <= 1


@given(_OPERATIONS)
def test_a_memory_backend_keeps_its_limit_and_the_entry_set_last(operations: list[tuple[str, str]]) -> None:
    backend = MemoryBackend(max_entries=3)
    for operation, key in operations:
        match operation:
            case "set":
                backend.set(key, key.encode())
                assert backend.get(key) == key.encode()
            case "get":
                backend.get(key)
            case "delete":
                backend.delete(key)
            case _:
                backend.add(key, b"owner", ttl=10)
        assert sum(value is not None for value in backend.get_many(list("abcdef"))) <= 3
