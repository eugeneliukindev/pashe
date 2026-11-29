from __future__ import annotations

import asyncio
import random
import secrets
import time
from typing import TYPE_CHECKING, Final, final

from pashe._internal.async_.tasks import ashield
from pashe._internal.keys import KeyPrefix
from pashe.errors import BackendError
from pashe.hooks import Failure, Operation

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe._internal.async_.backends.backend import AsyncBackend
    from pashe.hooks import Hook

_OWNER_BYTES: Final = 16
_FIRST_PAUSE_SECONDS: Final = 0.01  # seconds before the first new check of a busy lock
_LONGEST_PAUSE_SECONDS: Final = 0.5
_PAUSES_PER_TTL: Final = 10  # a waiter checks at least this often within the ttl of the lock
_JITTER: Final = 0.5  # a pause is cut by up to this share, so waiters do not check together


async def atake(
    backend: AsyncBackend,
    slots: Sequence[str],
    ttl: float,
    *,
    timeout: float | None = None,  # noqa: ASYNC109 - bounds the wait, not the block that holds the lock
    key: str,
    hooks: Hook,
) -> AsyncLease | None:
    """A slot of the lock, waiting while each is taken; None after timeout."""
    backoff = _Backoff(ttl, timeout)
    lease = await atry_take(backend, slots, ttl, key=key, hooks=hooks)
    while lease is None:
        pause = backoff.next_pause()
        if pause is None:
            return None
        await asyncio.sleep(pause)
        lease = await atry_take(backend, slots, ttl, key=key, hooks=hooks)
    return lease


async def atry_take(
    backend: AsyncBackend,
    slots: Sequence[str],
    ttl: float,
    *,
    key: str,
    hooks: Hook,
) -> AsyncLease | None:
    """A slot of the lock if one is free now."""
    first = random.randrange(len(slots))  # noqa: S311 - spreads the holders over the slots, not a secret
    for slot in (*slots[first:], *slots[:first]):
        lease = AsyncLease(backend, slot, secrets.token_hex(_OWNER_BYTES).encode(), key=key, hooks=hooks)
        if await lease.take(ttl):  # noqa: WPS476 - the next slot only if this one is taken
            return lease
    return None


@final
class AsyncLease:
    # A lock taken in the backend: only its holder, by the owner token, extends and releases it.
    __slots__ = ("_backend", "_hooks", "_key", "_owner", "_slot")

    def __init__(
        self,
        backend: AsyncBackend,
        slot: str,
        owner: bytes,
        *,
        key: str,
        hooks: Hook,
    ) -> None:
        self._backend = backend
        self._slot = slot  # the key in the backend of the slot it holds
        self._owner = owner
        self._key = key  # what a failure of its release names: the key of the lock, as its caller named it
        self._hooks = hooks

    async def take(self, ttl: float) -> bool:
        """False if someone else holds the slot; a failing backend raises."""
        try:
            return await self._backend.set_if_absent(self._slot, self._owner, ttl=ttl)
        except Exception:
            raise
        except BaseException:  # cancelled, maybe after the backend stored it: given back, not held until ttl
            await self.release()
            raise

    async def extend(self, ttl: float) -> bool:
        """False if the lock expired and may be someone else's now; a failing backend raises."""
        return await self._backend.expire_if_equals(self._slot, self._owner, ttl)

    async def release(self) -> None:
        """No caller waits for an error of a release: it goes to on_error."""
        try:
            await ashield(
                self._backend.delete_if_equals(self._slot, self._owner)
            )  # a cancelled caller still releases it
        except BackendError as error:
            self._hooks.on_error(Failure(Operation.RELEASE_LOCK, self._key, error))


@final
class AsyncLoadLocks:
    # The locks a cache takes in its backend around its own loads, apart from the keys of results:
    # one load of a key at a time, as Stampede.lock_for asks, and one reload of a key at a time. A
    # failing backend raises: the caller loads all the same and tells its hooks.
    __slots__ = ("_backend", "_hooks")

    def __init__(self, backend: AsyncBackend, *, hooks: Hook) -> None:
        self._backend = backend
        self._hooks = hooks

    async def take_load(self, key: str, ttl: float) -> AsyncLease | None:
        """Waits while another load of key holds it: None only for a timeout, which it has none of."""
        lock_key = KeyPrefix.STAMPEDE_LOCK + key
        return await atake(self._backend, (lock_key,), ttl, key=key, hooks=self._hooks)

    async def try_take_revalidation(self, key: str, ttl: float) -> AsyncLease | None:
        """None while another reload of key holds it."""
        lock_key = KeyPrefix.REVALIDATION_LOCK + key
        return await atry_take(self._backend, (lock_key,), ttl, key=key, hooks=self._hooks)


@final
class _Backoff:
    __slots__ = ("_deadline", "_longest", "_pause")

    def __init__(self, ttl: float, timeout: float | None) -> None:
        self._pause = _FIRST_PAUSE_SECONDS
        self._longest = max(_FIRST_PAUSE_SECONDS, min(_LONGEST_PAUSE_SECONDS, ttl / _PAUSES_PER_TTL))
        self._deadline = None if timeout is None else time.monotonic() + timeout

    def next_pause(self) -> float | None:
        pause = self._pause * random.uniform(1 - _JITTER, 1)  # noqa: S311 - jitter, not a secret
        self._pause = min(self._pause * 2, self._longest)
        if self._deadline is None:
            return pause
        left = self._deadline - time.monotonic()
        return None if left <= 0 else min(pause, left)
