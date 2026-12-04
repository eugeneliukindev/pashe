"""A model of what every backend keeps: a dict of a value and a TTL per key, which random runs of calls agree with.

The tests of each side drive it: test_model_threads.py over a backend of the sync side, test_model_asyncio.py
over one of the async side, from a thread of its own.
"""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING, Final

import pytest
from hypothesis import settings, strategies
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from pashe.errors import EntryTypeError

if TYPE_CHECKING:
    from pashe.backends import Backend

_KEYS = strategies.sampled_from(["a", "b", "c", "n"])
_VALUES = strategies.sampled_from([b"", b"x", b"1", b"-2", b"01", b'{"a":1}'])
_TTLS = strategies.sampled_from([None, 3600.0, 7200.0])  # long: the model never waits for real time
_BY = strategies.integers(-100, 100)
_INTEGER = re.compile(rb"0|-?[1-9][0-9]*")


# each step is a call to a server: few runs, and a short one each, keep the test in seconds
CHECKS: Final = settings(max_examples=15, stateful_step_count=20, deadline=None)


def model_of(backend: Backend) -> type[RuleBasedStateMachine]:  # noqa: C901 - one rule a method of the contract
    """Return the state machine of hypothesis that runs random calls on backend, an empty one, against the model."""

    class Model(RuleBasedStateMachine):
        def __init__(self) -> None:
            super().__init__()

            backend.delete_many(["a", "b", "c", "n"])
            self.entries: dict[str, tuple[bytes, float]] = {}

        @rule(key=_KEYS, value=_VALUES, ttl=_TTLS)
        def set(self, key: str, value: bytes, ttl: float | None) -> None:
            backend.set(key, value, ttl=ttl)

            self.entries[key] = (value, ttl or math.inf)

        @rule(values=strategies.dictionaries(_KEYS, _VALUES, max_size=3), ttl=_TTLS)
        def set_many(self, values: dict[str, bytes], ttl: float | None) -> None:
            backend.set_many(values, ttl=ttl)

            self.entries.update({key: (value, ttl or math.inf) for key, value in values.items()})

        @rule(key=_KEYS, value=_VALUES, ttl=_TTLS)
        def add(self, key: str, value: bytes, ttl: float | None) -> None:
            added = backend.add(key, value, ttl=ttl)

            held = self.entries.get(key)
            assert added == (held is None or held[0] == value)
            if added:
                self.entries[key] = (value, ttl or math.inf)

        @rule(key=_KEYS)
        def delete(self, key: str) -> None:
            assert backend.delete(key) == (self.entries.pop(key, None) is not None)

        @rule(keys=strategies.lists(_KEYS, max_size=4))
        def delete_many(self, keys: list[str]) -> None:
            removed = backend.delete_many(keys)

            assert removed == sum(self.entries.pop(key, None) is not None for key in dict.fromkeys(keys))

        @rule(key=_KEYS, value=_VALUES)
        def delete_if_equals(self, key: str, value: bytes) -> None:
            equal = key in self.entries and self.entries[key][0] == value

            assert backend.delete_if_equals(key, value) == equal
            if equal:
                del self.entries[key]

        @rule(key=_KEYS, value=_VALUES, ttl=_TTLS.filter(lambda ttl: ttl is not None))
        def expire_if_equals(self, key: str, value: bytes, ttl: float) -> None:
            equal = key in self.entries and self.entries[key][0] == value

            assert backend.expire_if_equals(key, value, ttl) == equal
            if equal:
                self.entries[key] = (value, ttl)

        @rule(key=_KEYS, value=_VALUES, new_value=_VALUES, ttl=_TTLS)
        def set_if_equals(self, key: str, value: bytes, new_value: bytes, ttl: float | None) -> None:
            equal = key in self.entries and self.entries[key][0] == value

            assert backend.set_if_equals(key, value, new_value, ttl=ttl) == equal
            if equal:
                self.entries[key] = (new_value, ttl or math.inf)

        @rule(key=_KEYS, by=_BY, ttl=_TTLS)
        def incr(self, key: str, by: int, ttl: float | None) -> None:
            held = self.entries.get(key)

            if held is not None and not _INTEGER.fullmatch(held[0]):
                with pytest.raises(EntryTypeError):
                    backend.incr(key, by, ttl=ttl)
                return
            total = (0 if held is None else int(held[0])) + by
            assert backend.incr(key, by, ttl=ttl) == total
            self.entries[key] = (str(total).encode(), (ttl or math.inf) if held is None else held[1])

        @rule(key=_KEYS, ttl=_TTLS.filter(lambda ttl: ttl is not None))
        def expire(self, key: str, ttl: float) -> None:
            assert backend.expire(key, ttl) == (key in self.entries)
            if key in self.entries:
                self.entries[key] = (self.entries[key][0], ttl)

        @invariant()
        def reads_agree(self) -> None:
            keys = ["a", "b", "c", "n"]

            values = backend.get_many(keys)
            left = [backend.ttl(key) for key in keys]

            assert values == [self.entries.get(key, (None,))[0] for key in keys]
            for key, seconds in zip(keys, left, strict=True):
                if key not in self.entries:
                    assert seconds is None
                elif self.entries[key][1] == math.inf:
                    assert seconds == math.inf
                else:
                    assert seconds is not None
                    assert 0 < seconds <= self.entries[key][1]

    return Model
