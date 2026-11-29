from __future__ import annotations

from typing import TYPE_CHECKING, final, override

from pashe._internal.keys import OwnTag, parse_entry_key, parse_entry_tags

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from pashe._internal.async_.cache.function_cache import AsyncFunctionCache
    from pashe.options import Tags


@final
class AsyncEntries[R]:
    """Entries of one type and one policy, found by keys of yours: for code with no function to decorate.

    ``cache.entries(...)`` makes it once, as a decorator would be, so the loads of a key are shared
    among its calls. Keys and tags are the text you give, under the prefix of the cache.

    Examples:
        >>> from pashe import AsyncCache
        >>> from pashe.backends import AsyncMemoryBackend
        >>> cache = AsyncCache(AsyncMemoryBackend())
        >>> users = cache.entries("users", dict[str, int], ttl=60)
        >>> async def load() -> dict[str, int]:
        ...     return {"id": 1}
        >>> await users.get_or_load("user:1", load, tags=["user:1"])
        {'id': 1}
    """

    __slots__ = ("_function_cache", "_name", "_own_tags")

    def __init__(self, name: str, function_cache: AsyncFunctionCache[R]) -> None:
        """Made by cache.entries, not by hand.

        Args:
            name: the name of the entries, for the hooks and for invalidate_all.
            function_cache: reads and writes the entries in the backend.
        """
        self._name = name
        self._function_cache = function_cache
        self._own_tags = (OwnTag.FUNCTION + name, OwnTag.ALL)

    async def get_or_load(
        self,
        key: str,
        load: Callable[[], Awaitable[R]],
        /,
        *,
        tags: Tags = (),
    ) -> R:
        """Return the cached value of key, or call load and cache what it returns, as a cached function does.

        Args:
            key: the key, such as ``"user:1"``; cache.fill makes one with a digest.
            load: a function of no arguments, such as ``functools.partial(load_user, 1)``.
            tags: the tags of the value; get and set of key take the same ones.

        Returns:
            The value, decoded as the type of the entries.

        Raises:
            NotFoundError: load raised one of Negative.on, now or when it was cached.
            InvalidOptionsError: key or a tag starts with ``"__"``, as those of the cache's own do.

        Examples:
            The second call answers from the cache, and load does not run again.

            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> users = AsyncCache(AsyncMemoryBackend()).entries("users", dict[str, str], ttl=60)
            >>> async def load_ada() -> dict[str, str]:
            ...     print("loading")
            ...     return {"email": "ada@example.com"}
            >>> await users.get_or_load("user:1", load_ada)
            loading
            {'email': 'ada@example.com'}
            >>> await users.get_or_load("user:1", load_ada)
            {'email': 'ada@example.com'}
        """
        return await self._function_cache.get_or_load(parse_entry_key(key), self._tags(tags), load)

    async def get(self, key: str, /, *, tags: Tags = ()) -> R | None:
        """Return the fresh value of key, loading nothing; None if none is fresh.

        Args:
            key: the key.
            tags: the tags the value was stored with: with others it is a miss.

        Returns:
            The value, decoded as the type of the entries; None if none is fresh.

        Raises:
            BackendError: the backend failed: there is no load to answer with.

        Examples:
            A value is found only with the tags it was stored with.

            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> flags = AsyncCache(AsyncMemoryBackend()).entries("flags", dict[str, bool], ttl=30)
            >>> await flags.set("checkout", {"new_flow": True}, tags=["flags"])
            >>> await flags.get("checkout", tags=["flags"])
            {'new_flow': True}
            >>> await flags.get("checkout") is None
            True
        """
        return await self._function_cache.get(parse_entry_key(key), self._tags(tags))

    async def set(
        self,
        key: str,
        value: R,
        /,
        *,
        tags: Tags = (),
    ) -> None:
        """Store value under key, with the TTL of the entries.

        Args:
            key: the key.
            value: the value.
            tags: the tags of the value.

        Raises:
            BackendError: the backend failed, and nothing is stored.

        Examples:
            A value set by hand answers get_or_load, so its load does not run.

            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> users = AsyncCache(AsyncMemoryBackend()).entries("users", dict[str, str], ttl=60)
            >>> await users.set("user:1", {"email": "ada@example.com"})
            >>> async def load_ada() -> dict[str, str]:
            ...     raise AssertionError("not called")
            >>> await users.get_or_load("user:1", load_ada)
            {'email': 'ada@example.com'}
        """
        await self._function_cache.set(parse_entry_key(key), self._tags(tags), value)

    async def delete(self, key: str, /) -> bool:
        """Delete the value of key from the backend.

        Args:
            key: the key.

        Returns:
            Whether there was a stored value.

        Raises:
            BackendError: the backend failed.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> users = AsyncCache(AsyncMemoryBackend()).entries("users", dict[str, str], ttl=60)
            >>> await users.set("user:1", {"email": "ada@example.com"})
            >>> await users.delete("user:1")
            True
            >>> await users.delete("user:1")
            False
        """
        return await self._function_cache.delete(parse_entry_key(key))

    async def invalidate_all(self) -> None:
        """Make every value of these entries a miss at once, whatever its key; no scan.

        Raises:
            BackendError: the backend failed.

        Examples:
            The entries of another name over the same cache stay.

            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> users = cache.entries("users", dict[str, int], ttl=60)
            >>> teams = cache.entries("teams", dict[str, int], ttl=60)
            >>> await users.set("1", {"id": 1})
            >>> await teams.set("1", {"id": 7})
            >>> await users.invalidate_all()
            >>> await users.get("1") is None
            True
            >>> await teams.get("1")
            {'id': 7}
        """
        await self._function_cache.invalidate_tags(self._own_tags[:1])

    @override
    def __repr__(self) -> str:
        """Show the entries by their name."""
        return f"{type(self).__name__}({self._name!r})"

    def _tags(self, tags: Tags) -> tuple[str, ...]:
        return (*parse_entry_tags(tags), *self._own_tags)
