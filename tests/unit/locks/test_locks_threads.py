"""Locks of threads: a sync block runs to its end, and a lock lost while it ran is raised after it."""

from __future__ import annotations

import time
from typing import override

import pytest

from pashe import Locks
from pashe.backends import MemoryBackend
from pashe.errors import BackendError, LockLoss, LockLostError


def test_a_lock_lost_is_raised_after_the_block() -> None:
    backend = _ExtensionsFail()
    lock = Locks(backend).lock("job", ttl=0.06)
    lock.__enter__()

    backend.failure = BackendError("the backend is down")
    time.sleep(0.1)

    with pytest.raises(LockLostError) as raised:
        lock.__exit__(None, None, None)

    assert raised.value.reason is LockLoss.NOT_EXTENDED
    assert isinstance(raised.value.__cause__, BackendError)


def test_one_failed_extension_keeps_the_lock() -> None:
    backend = _ExtensionsFail()
    lock = Locks(backend).lock("job", ttl=1)  # room for a slow runner to extend it after the blip
    lock.__enter__()

    backend.failure, backend.once = BackendError("a blip"), True
    time.sleep(1.2)

    lock.__exit__(None, None, None)
    assert backend.raised == 1


def test_a_bug_of_the_extender_is_raised_after_the_block() -> None:
    backend = _ExtensionsFail()
    lock = Locks(backend).lock("job", ttl=0.06)
    lock.__enter__()

    backend.failure = ZeroDivisionError()
    time.sleep(0.1)

    with pytest.raises(ZeroDivisionError):
        lock.__exit__(None, None, None)


def test_a_lock_lost_refuses_to_be_entered_inside_its_own_block() -> None:
    backend = _ExtensionsFail()
    lock = Locks(backend).lock("job", ttl=0.06)
    lock.__enter__()
    backend.failure = BackendError("the backend is down")
    time.sleep(0.1)

    with pytest.raises(RuntimeError, match="inside its own block"):
        lock.__enter__()

    with pytest.raises(LockLostError):
        lock.__exit__(None, None, None)


class _ExtensionsFail(MemoryBackend):
    """A backend that cannot extend a lock once failure is set: it raises it, as one down raises BackendError."""

    def __init__(self) -> None:
        super().__init__()

        self.failure: Exception | None = None
        self.once = False  # the failure is raised by the next extension alone
        self.raised = 0

    @override
    def expire_if_equals(
        self,
        key: str,
        value: bytes,
        ttl: float,
        /,
    ) -> bool:
        failure = self.failure
        if failure is not None:
            if self.once:
                self.failure = None
            self.raised += 1
            raise failure
        return super().expire_if_equals(key, value, ttl)
