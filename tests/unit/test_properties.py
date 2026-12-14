"""Properties of the pure parts of pashe: what holds for every input, not only for the examples of the other tests."""

from __future__ import annotations

import contextlib
import itertools
import math

import pytest
from hypothesis import assume, given, strategies
from hypothesis.stateful import RuleBasedStateMachine, rule

from pashe import Cache, CachedFunction, RateLimiter
from pashe._internal.backoff import Delays
from pashe._internal.cache.entry import Entry, EntryKind, Packing
from pashe._internal.keys.template import canonical_bytes
from pashe._internal.web.headers import has_matching_etag, parse_if_none_match
from pashe.backends import MemoryBackend
from pashe.errors import EntryError, RateLimitedError
from pashe.limits import RateLimitState, SlidingWindow
from pashe.options import Backoff
from tests.harness.helpers import Clock

_INT64 = strategies.integers(-(2**63), 2**63 - 1)
_SECONDS = strategies.floats(0.001, 1e6, allow_nan=False, allow_infinity=False)
_NOW = strategies.floats(0, 1e10, allow_nan=False, allow_infinity=False)
_HEX = strategies.binary(min_size=8, max_size=8).map(lambda raw: raw.hex().encode())
_ENTRIES = strategies.builds(
    Entry,
    stale_at=strategies.floats(allow_nan=False),
    load_seconds=strategies.floats(0, 1e6),
    kind=strategies.sampled_from(EntryKind),
    packing=strategies.sampled_from(Packing),
    type_fingerprint=_HEX,
    payload=strategies.binary(),
)


_VERSIONS = strategies.lists(_HEX, max_size=4)
_OPERATIONS = strategies.lists(
    strategies.tuples(strategies.sampled_from(["set", "get", "delete", "lock"]), strategies.sampled_from("abcdef")),
    max_size=60,
)


_ITEMS = strategies.sampled_from([1, 2, 3])
_FUNCTIONS = strategies.sampled_from(["price", "label"])


class _CacheModel(RuleBasedStateMachine):
    """Random runs of calls, writes and invalidations agree with a dict of what each function has stored.

    Two functions share the tag of an item, so a tag reaches both, and invalidate_all one of them.
    """

    def __init__(self) -> None:
        super().__init__()

        self.source = {1: 10, 2: 20, 3: 30}
        self.stored: dict[str, dict[int, int]] = {"price": {}, "label": {}}

        self.held: dict[str, set[int]] = {"price": set(), "label": set()}  # in the backend, valid or not

        source = self.source
        cache = Cache(MemoryBackend())

        @cache(ttl=3600, key="price:{item}", tags=["item:{item}", "all"])
        def price(item: int) -> int:
            return source[item]

        @cache(ttl=3600, key="label:{item}", tags=["item:{item}"])
        def label(item: int) -> int:
            return -source[item]

        self.price, self.label, self.cache = price, label, cache

    @rule(item=_ITEMS, value=strategies.integers(0, 99))
    def write_the_source(self, item: int, value: int) -> None:
        self.source[item] = value

    @rule(name=_FUNCTIONS, item=_ITEMS)
    def call(self, name: str, item: int) -> None:
        expected = self.stored[name].setdefault(item, self._loaded(name, item))
        self.held[name].add(item)

        assert self._function(name)(item) == expected

    @rule(name=_FUNCTIONS, item=_ITEMS)
    def get(self, name: str, item: int) -> None:
        assert self._function(name).get(item) == self.stored[name].get(item)

    @rule(name=_FUNCTIONS, item=_ITEMS, value=strategies.integers(100, 199))
    def set(self, name: str, item: int, value: int) -> None:
        self._function(name).set(value, item)

        self.stored[name][item] = value
        self.held[name].add(item)

    @rule(name=_FUNCTIONS, item=_ITEMS)
    def refresh(self, name: str, item: int) -> None:
        self.stored[name][item] = self._loaded(name, item)
        self.held[name].add(item)

        assert self._function(name).refresh(item) == self.stored[name][item]

    @rule(name=_FUNCTIONS, item=_ITEMS)
    def delete(self, name: str, item: int) -> None:
        self.stored[name].pop(item, None)

        # an invalidated entry stays in the backend until its TTL, so it was there to delete
        assert self._function(name).delete(item) == (item in self.held[name])
        self.held[name].discard(item)

    @rule(item=_ITEMS)
    def invalidate_the_tag_of_an_item(self, item: int) -> None:
        self.cache.invalidate_tags(f"item:{item}")

        for stored in self.stored.values():
            stored.pop(item, None)

    @rule()
    def invalidate_the_tag_of_one_function(self) -> None:
        self.cache.invalidate_tags("all")

        self.stored["price"].clear()

    @rule(name=_FUNCTIONS)
    def invalidate_all(self, name: str) -> None:
        self._function(name).invalidate_all()

        self.stored[name].clear()

    def _function(self, name: str) -> CachedFunction[[int], int]:
        return self.price if name == "price" else self.label

    def _loaded(self, name: str, item: int) -> int:
        return self.source[item] if name == "price" else -self.source[item]


test_a_cache_agrees_with_a_model_in_any_order_of_calls = _CacheModel.TestCase


@given(_ENTRIES, _VERSIONS)
def test_an_entry_reads_back_as_it_was_stored(entry: Entry, versions: list[bytes]) -> None:
    assert Entry.from_bytes(entry.to_bytes(versions)) == (entry, versions)


def test_the_bytes_of_an_entry_are_the_format_in_backends() -> None:
    """After the release these bytes lie in backends: they change only together with the version, the first word."""
    entry = Entry(
        stale_at=1764000300.0,
        load_seconds=0.25,
        kind=EntryKind.RESULT,
        packing=Packing.COMPRESSED,
        type_fingerprint=b"9687dfb8c0ce3423",
        payload=b"{}",
    )

    raw = entry.to_bytes([b"0be3ab06f1d5cb80", b"2a426a0d76c55500"])

    assert raw == (b"1 1764000300.0 0.25 result compressed 9687dfb8c0ce3423 0be3ab06f1d5cb80.2a426a0d76c55500\n{}")


@given(strategies.binary())
def test_bytes_from_the_backend_are_an_entry_or_a_codec_error(raw: bytes) -> None:
    with contextlib.suppress(EntryError):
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

    waits: list[float] = []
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

    waits: list[float] = []
    for cost in costs:
        try:
            limiter.count(limit, "api", cost=cost)
        except RateLimitedError as refused:
            waits.append(refused.retry_after_seconds)
            clock.now += refused.retry_after_seconds
            limiter.count(limit, "api", cost=cost)

    assert all(wait > 0 for wait in waits)


# etagc of RFC 9110: no double quote, a comma and a backslash included
@given(
    strategies.text(
        alphabet=strategies.characters(blacklist_characters='"', blacklist_categories=["Zs", "Cc"]), min_size=1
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
    assert canonical_bytes(values) == canonical_bytes(reversed_order)
    assert canonical_bytes(set(values)) == canonical_bytes(set(reversed_order))
    # a set of mixed types has no order of its own: its members sort by their canonical form. The same members, as
    # False and 0 are equal to Python yet another key, so one set of them keeps whichever came first
    members = list(set(values.values()))
    assert canonical_bytes(set(members)) == canonical_bytes(set(reversed(members)))  # noqa: C414 - the order it tests


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"2 x", id="another-format"),
        pytest.param(b"1 1764000300.0 0.25", id="header-cut-short"),
        pytest.param(b"1 soon 0.25 result plain 96 0b\n{}", id="a-time-of-no-number"),
    ],
)
def test_a_cut_or_older_entry_is_a_codec_error(raw: bytes) -> None:
    with pytest.raises(EntryError):
        Entry.from_bytes(raw)


def test_a_retry_waits_longer_while_tries_keep_failing_and_starts_over_after_a_calm() -> None:
    clock = Clock()
    delays = Delays(Backoff(), clock)

    waits: list[float] = []
    for _ in range(8):
        waits.append(delays.next_delay())
        clock.now += 1
    clock.now += 600
    after_calm = delays.next_delay()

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
