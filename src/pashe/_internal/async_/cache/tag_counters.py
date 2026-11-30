from __future__ import annotations

import random
from typing import TYPE_CHECKING, Final, final

from pashe._internal.cache.generations import invalidation_step, random_start
from pashe._internal.layout import OWN, KeyPrefix
from pashe.errors import CodecError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe._internal.async_.backends.backend import AsyncBackend
    from pashe._internal.cache.generations import Generations
    from pashe.options import Invalidation

_MONTH_SECONDS: Final = 2_592_000


@final
class AsyncTagCounters:
    # The counters in the backend that hold the generation of each tag. A tag of yours may name one
    # user, so its counter lives for ttl, renewed now and then while it is read: without an end, every
    # user ever seen would keep one. The tags of pashe are few, and each covers everything: theirs stay.
    # A counter that ended starts from another number, and the entries of its tag are misses.
    __slots__ = ("_backend", "_renew_chance", "_ttl")

    def __init__(
        self,
        backend: AsyncBackend,
        *,
        ttl: float = _MONTH_SECONDS,
        renew_chance: float = 0.001,
    ) -> None:
        """``renew_chance``: of a read to give one of its counters ttl again."""
        self._backend = backend
        self._ttl = ttl
        self._renew_chance = renew_chance

    def keys(self, tags: Sequence[str]) -> list[str]:
        """The keys of the counters, to read in one call with the entries."""
        return [KeyPrefix.TAG + tag for tag in tags]

    async def read(self, tags: Sequence[str]) -> Generations:
        return await self.generations(tags, await self._backend.get_many(self.keys(tags)))

    async def generations(self, tags: Sequence[str], raws: Sequence[bytes | None]) -> Generations:
        """The generation of each tag, from what the backend keeps under its key; a missing one starts."""
        if None in raws:
            raws = [raw or await self._start(tag) for tag, raw in zip(tags, raws, strict=True)]  # noqa: WPS476 - once per new tag
        if tags and random.random() < self._renew_chance:  # noqa: S311 - a spread, not a secret
            await self._renew(random.choice(tags))  # noqa: S311
        try:
            return tuple([int(raw) for raw in raws if raw is not None])
        except ValueError as error:
            msg = "the counter of a tag is not an integer"
            raise CodecError(msg) from error

    async def advance(self, tag: str, invalidation: Invalidation) -> None:
        """Change the generation of tag, so the entries stored before are of an older one."""
        # INCRBY alone would start a missing counter at 0
        await self._create(tag)
        await self._backend.incr(KeyPrefix.TAG + tag, invalidation_step(invalidation))

    async def _start(self, tag: str) -> bytes:
        created = await self._create(tag)
        if created is not None:
            return created
        # another process started it meanwhile; if it is gone again, the entry is a miss the next time
        return await self._backend.get(KeyPrefix.TAG + tag) or b"0"

    async def _create(self, tag: str) -> bytes | None:
        """The generation a counter starts with now; None if there is one already."""
        start = str(random_start()).encode()
        if not await self._backend.set_if_absent(KeyPrefix.TAG + tag, start):
            return None
        await self._renew(tag)
        return start

    async def _renew(self, tag: str) -> None:
        if not tag.startswith(OWN):
            await self._backend.expire(KeyPrefix.TAG + tag, self._ttl)
