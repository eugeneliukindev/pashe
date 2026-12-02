from __future__ import annotations

import random
import secrets
from typing import TYPE_CHECKING, Final, final

from pashe._internal.keys.layout import OWN, KeyPrefix
from pashe.errors import EntryError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe._internal.backends.backend_async import AsyncBackend

_MONTH_SECONDS: Final = 2_592_000


@final
class AsyncTagVersions:
    # The version of each tag, in the backend: random, and another one after each invalidation. A tag of yours
    # may name one user, so its version lives for ttl, renewed now and then while it is read: without an end,
    # every user ever seen would keep one. The tags of pashe are few, and each covers everything: theirs stay.
    # A version that ended starts anew, and the entries of its tag are misses.
    __slots__ = ("_backend", "_renew_chance", "_ttl")

    def __init__(
        self,
        backend: AsyncBackend,
        *,
        ttl: float = _MONTH_SECONDS,
        renew_chance: float = 0.001,
    ) -> None:
        """``renew_chance``: of a read to give one of its versions ttl again."""
        self._backend = backend
        self._ttl = ttl
        self._renew_chance = renew_chance

    def keys(self, tags: Sequence[str]) -> list[str]:
        """The keys of the versions, to read in one call with the entries."""
        return [KeyPrefix.TAG + tag for tag in tags]

    async def get(self, tags: Sequence[str]) -> list[bytes]:
        return await self.versions_of(tags, await self._backend.get_many(self.keys(tags)))

    async def versions_of(self, tags: Sequence[str], raws: Sequence[bytes | None]) -> list[bytes]:
        """The version of each tag, from what the backend stores under its key; a missing one starts."""
        versions = [raw or await self._add_version(tag) for tag, raw in zip(tags, raws, strict=True)]  # noqa: WPS476 - once per new tag
        if tags and random.random() < self._renew_chance:  # noqa: S311 - a spread, not a secret
            await self._renew(random.choice(tags))  # noqa: S311
        if versions and not b"".join(versions).isalnum():
            msg = "what is stored under the key of a tag is not letters and digits"
            raise EntryError(msg)
        return versions

    async def invalidate(self, tags: Sequence[str]) -> None:
        """Give each tag another version, so the entries stored before are of an older one."""
        yours = {KeyPrefix.TAG + tag: _new_version() for tag in tags if not tag.startswith(OWN)}
        own = {KeyPrefix.TAG + tag: _new_version() for tag in tags if tag.startswith(OWN)}
        if yours:
            await self._backend.set_many(yours, ttl=self._ttl)
        if own:
            await self._backend.set_many(own)

    async def _add_version(self, tag: str) -> bytes:
        version = _new_version()
        if await self._backend.add(KeyPrefix.TAG + tag, version):
            await self._renew(tag)
            return version
        # another process started it meanwhile; if it is gone again, the entry is a miss the next time
        return await self._backend.get(KeyPrefix.TAG + tag) or version

    async def _renew(self, tag: str) -> None:
        if not tag.startswith(OWN):
            await self._backend.expire(KeyPrefix.TAG + tag, self._ttl)


def _new_version() -> bytes:
    # of the system, not of random: after a fork, two processes would draw one and the same
    return secrets.token_hex(8).encode()
