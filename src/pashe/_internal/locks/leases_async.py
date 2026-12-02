from __future__ import annotations

import asyncio
import random
import secrets
import time
from typing import TYPE_CHECKING, Final, final

from pashe._internal.backoff import Backoff, Delays
from pashe._internal.side_async import ashield
from pashe.errors import BackendError
from pashe.hooks import ErrorEvent, Operation

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe._internal.backends.backend_async import AsyncBackend
    from pashe.hooks import Hook

_TOKEN_BYTES: Final = 16
_FIRST_PAUSE_SECONDS: Final = 0.01
_LONGEST_PAUSE_SECONDS: Final = 0.5
_PAUSES_PER_TTL: Final = 10


@final
class AsyncLeases:
    # The locks one owner takes in its backend, each in one of its slots. A failing backend raises: what to do without
    # the lock is the caller's to say.
    __slots__ = ("_backend", "_hooks")

    def __init__(self, backend: AsyncBackend, *, hooks: Hook) -> None:
        """``hooks``: hear of a release that fails."""
        self._backend = backend
        self._hooks = hooks

    async def acquire(
        self,
        slots: Sequence[str],
        ttl: float,
        *,
        timeout: float | None = None,  # noqa: ASYNC109 - bounds the wait, not the block that holds the lock
        key: str,
    ) -> AsyncLease | None:
        """A slot of the lock, waiting while each is taken; None after timeout."""
        # a check every tenth of ttl at most, so a lock given back is taken soon
        longest = max(_FIRST_PAUSE_SECONDS, min(_LONGEST_PAUSE_SECONDS, ttl / _PAUSES_PER_TTL))
        pauses = Delays(Backoff(first=_FIRST_PAUSE_SECONDS, longest=longest))
        deadline = None if timeout is None else time.monotonic() + timeout
        lease = await self.try_acquire(slots, ttl, key=key)
        while lease is None:
            pause = pauses.next_delay()
            if deadline is not None:
                left = deadline - time.monotonic()
                if left <= 0:
                    return None
                pause = min(pause, left)
            await asyncio.sleep(pause)
            lease = await self.try_acquire(slots, ttl, key=key)
        return lease

    async def try_acquire(
        self,
        slots: Sequence[str],
        ttl: float,
        *,
        key: str,
    ) -> AsyncLease | None:
        """A slot of the lock if one is free now."""
        first = random.randrange(len(slots))  # noqa: S311 - spreads the holders over the slots, not a secret
        for slot in (*slots[first:], *slots[:first]):
            lease = AsyncLease(
                self._backend, slot, secrets.token_hex(_TOKEN_BYTES).encode(), key=key, hooks=self._hooks
            )
            if await lease.acquire(ttl):  # noqa: WPS476 - the next slot only if this one is taken
                return lease
        return None


@final
class AsyncLease:
    # A lock taken in the backend: only its holder, by its token, extends and releases it.
    __slots__ = ("_backend", "_hooks", "_key", "_slot", "_token")

    def __init__(
        self,
        backend: AsyncBackend,
        slot: str,
        token: bytes,
        *,
        key: str,
        hooks: Hook,
    ) -> None:
        self._backend = backend
        self._slot = slot
        self._token = token
        self._key = key
        self._hooks = hooks

    async def acquire(self, ttl: float) -> bool:
        """False if someone else holds the slot; a failing backend raises."""
        try:
            return await self._backend.add(self._slot, self._token, ttl=ttl)
        except Exception:
            raise
        except BaseException:
            # cancelled, maybe after the backend stored it: given back, not held until ttl
            await self.release()
            raise

    async def extend(self, ttl: float) -> bool:
        """False if the lock expired and may be someone else's now; a failing backend raises."""
        return await self._backend.expire_if_equals(self._slot, self._token, ttl)

    async def release(self) -> None:
        """No caller waits for an error of a release: it goes to on_error."""
        try:
            await ashield(self._backend.delete_if_equals(self._slot, self._token))
        except BackendError as error:
            self._hooks.on_error(ErrorEvent(Operation.RELEASE_LOCK, self._key, error))
