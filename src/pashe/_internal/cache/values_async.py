from __future__ import annotations

from typing import TYPE_CHECKING, final, overload, override

from pashe._internal.checks import validate_type
from pashe._internal.keys.layout import parse_entry_key
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterable, Mapping

    from pashe._internal.cache.function_calls_async import AsyncFunctionCalls
    from pashe._internal.cache.manual_results_async import AsyncManualResults
    from pashe._internal.cache.policy import Policy
    from pashe._internal.keys.entry_key import EntryKey
    from pashe._internal.keys.templates import KeyTemplates
    from pashe.options import Duration


@final
class AsyncValues[R]:
    """Values of one type and one policy, found by keys of yours: for code with no function to decorate.

    ``cache.values(...)`` makes it once, as a decorator would be, so the loads of a key are shared
    among its calls. A key is the text you give: it is stored under the prefix of the cache and
    the name, as ``name:key``. The tags of a value come from its key. There is no ``refresh``, as of
    a cached function: the loader comes with the call, ``get_or_load(key, load)``.

    Examples:
        >>> from pashe import AsyncCache
        >>> from pashe.backends import AsyncMemoryBackend
        >>> cache = AsyncCache(AsyncMemoryBackend())
        >>> codes = cache.values("login_codes", str, ttl=600)
        >>> await codes.set("ada@example.com", "482913")
        >>> await codes.get("ada@example.com")
        '482913'
        >>> await codes.delete("ada@example.com")
        True
    """

    __slots__ = ("_calls", "_keys", "_manual_results", "_name", "_policy")

    def __init__(
        self,
        name: str,
        keys: KeyTemplates,
        *,
        manual_results: AsyncManualResults[R],
        calls: AsyncFunctionCalls[R],
        policy: Policy,
    ) -> None:
        """Made by cache.values, not by hand.

        Args:
            name: the name of the values, for the hooks and for invalidate_all.
            keys: builds the stored key and the tags of a key of yours.
            manual_results: reads and writes the values in the backend.
            calls: answers from the cache, or loads.
            policy: checks the ttl of a call, as the one of every value was.
        """
        self._name = name
        self._keys = keys
        self._policy = policy
        self._manual_results = manual_results
        self._calls = calls

    @overload
    async def get(self, key: str, /) -> R | None: ...

    @overload
    async def get[D](self, key: str, /, default: D) -> R | D: ...

    async def get(self, key: str, /, default: object = None) -> object:
        """Return the fresh value of key, loading nothing; default if none is fresh.

        Args:
            key: the key.
            default: what a key with no fresh value returns, None by default; another one, such as a
                sentinel of yours, tells a stored None from a miss.

        Returns:
            The value, decoded as the type of the values; default if none is fresh.

        Raises:
            BackendError: the backend failed, and the cache has no fallback to answer.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> flags = AsyncCache(AsyncMemoryBackend()).values("flags", dict[str, bool], ttl=30)
            >>> await flags.set("checkout", {"new_flow": True})
            >>> await flags.get("checkout")
            {'new_flow': True}
            >>> await flags.get("search") is None
            True
            >>> await flags.get("search", {})
            {}
        """
        return await self._manual_results.get(self._entry_key(key), default)

    async def get_many(self, keys: Iterable[str], /) -> dict[str, R]:
        """Return the fresh values of keys, loading nothing, in one read of the backend.

        Args:
            keys: the keys.

        Returns:
            The value of every key that has a fresh one; a key with none is left out.

        Raises:
            BackendError: the backend failed, and the cache has no fallback to answer.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> rates = AsyncCache(AsyncMemoryBackend()).values("rates", float, ttl=60)
            >>> await rates.set_many({"EUR": 1.08, "GBP": 1.27})
            >>> await rates.get_many(["EUR", "GBP", "JPY"])
            {'EUR': 1.08, 'GBP': 1.27}
        """
        by_stored_key = {self._entry_key(key): key for key in keys}
        found = await self._manual_results.get_many(list(by_stored_key))
        values = {key: found.get(stored.key) for stored, key in by_stored_key.items()}
        return {key: value for key, value in values.items() if value is not None}

    async def get_or_load(
        self,
        key: str,
        load: Callable[[], Awaitable[R]],
        /,
    ) -> R:
        """Return the cached value of key, or call load and cache what it returns, as a cached function does.

        Args:
            key: the key, such as ``"1"``; cache.format makes one with a digest.
            load: a function of no arguments, such as ``functools.partial(load_user, 1)``.

        Returns:
            The value, decoded as the type of the values.

        Raises:
            NotFoundError: load raised one of NotFound.on, now or when it was cached.
            InvalidOptionsError: key starts with ``"__"``, as those of the cache's own do.
            LoadTimeoutError: the load ran past Load.timeout.

        Examples:
            The second call answers from the cache, and load does not run again.

            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> users = AsyncCache(AsyncMemoryBackend()).values("users", dict[str, str], ttl=60)
            >>> async def load_ada() -> dict[str, str]:
            ...     print("loading")
            ...     return {"email": "ada@example.com"}
            >>> await users.get_or_load("1", load_ada)
            loading
            {'email': 'ada@example.com'}
            >>> await users.get_or_load("1", load_ada)
            {'email': 'ada@example.com'}
        """
        return await self._calls.get_or_load(self._entry_key(key), load)

    async def set(
        self,
        key: str,
        value: R,
        /,
        *,
        ttl: Duration | None = None,
    ) -> None:
        """Store value under key.

        A load of the same key that runs in this process stores nothing over it. One that runs in another
        process may: after a write to the source, invalidate a tag, which reaches the loads of every process.

        Args:
            key: the key.
            value: the value.
            ttl: how long it is fresh, seconds or a timedelta, in place of the ttl of the values;
                None takes theirs.

        Raises:
            InvalidOptionsError: ttl is one values(...) would refuse, such as 0 with no window of Stale.
            BackendError: the backend failed, and the cache has no fallback to store it.

        Examples:
            A value set by hand answers get_or_load, so its load does not run.

            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> users = AsyncCache(AsyncMemoryBackend()).values("users", dict[str, str], ttl=60)
            >>> await users.set("1", {"email": "ada@example.com"}, ttl=30)
            >>> async def load_ada() -> dict[str, str]:
            ...     raise AssertionError("not called")
            >>> await users.get_or_load("1", load_ada)
            {'email': 'ada@example.com'}
        """
        await self._manual_results.set(self._entry_key(key), value, ttl=self._policy.parse_call_ttl(ttl))

    async def set_many(
        self,
        values: Mapping[str, R],
        /,
        *,
        ttl: Duration | None = None,
    ) -> None:
        """Store each value under its key, in one write of the backend.

        Args:
            values: the values by their keys.
            ttl: as in set, the same for each.

        Raises:
            InvalidOptionsError: ttl is one values(...) would refuse, such as 0 with no window of Stale.
            BackendError: the backend failed, and the cache has no fallback to store them.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> rates = AsyncCache(AsyncMemoryBackend()).values("rates", float, ttl=60)
            >>> await rates.set_many({"EUR": 1.08, "GBP": 1.27}, ttl=30)
            >>> await rates.get("EUR")
            1.08
        """
        by_entry_key = {self._entry_key(key): value for key, value in values.items()}
        await self._manual_results.set_many(by_entry_key, ttl=self._policy.parse_call_ttl(ttl))

    async def add(
        self,
        key: str,
        value: R,
        /,
        *,
        ttl: Duration | None = None,
    ) -> bool:
        """Store value under key unless a value is there already; whether it stored, at once in every process.

        One write of the backend decides, as SET NX of Redis does, so of two processes that add
        one key, one stores. A value no call would answer with, expired or invalidated, counts
        as none. For a value read later, such as the first of several results; to run a job once,
        take a lock of Locks.

        Args:
            key: the key.
            value: the value.
            ttl: as in set.

        Returns:
            Whether value was stored.

        Raises:
            InvalidOptionsError: ttl is one values(...) would refuse, such as 0 with no window of Stale.
            BackendError: the backend failed: a fallback in memory cannot promise one write across
                processes, so there is none.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> rates = AsyncCache(AsyncMemoryBackend()).values("rates", float, ttl=60)
            >>> await rates.add("EUR", 1.08), await rates.add("EUR", 1.09)
            (True, False)
            >>> await rates.get("EUR")
            1.08
        """
        return await self._manual_results.add(self._entry_key(key), value, ttl=self._policy.parse_call_ttl(ttl))

    async def touch(
        self,
        key: str,
        /,
        *,
        ttl: Duration | None = None,
    ) -> bool:
        """Make the fresh value of key fresh for ttl from now.

        Args:
            key: the key.
            ttl: as in set.

        Returns:
            Whether there was a fresh value.

        Raises:
            InvalidOptionsError: ttl is one values(...) would refuse, such as 0 with no window of Stale.
            BackendError: the backend failed, and the cache has no fallback to answer.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> sessions = AsyncCache(AsyncMemoryBackend()).values("sessions", str, ttl=600)
            >>> await sessions.set("abc", "ada")
            >>> await sessions.touch("abc", ttl=3600), await sessions.touch("gone")
            (True, False)
        """
        return await self._manual_results.touch(self._entry_key(key), ttl=self._policy.parse_call_ttl(ttl))

    async def delete(self, key: str, /) -> bool:
        """Delete the value of key from the backend.

        A load that runs in another process may store it again, as of set.

        Args:
            key: the key.

        Returns:
            Whether there was a stored value.

        Raises:
            BackendError: the backend failed.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> users = AsyncCache(AsyncMemoryBackend()).values("users", dict[str, str], ttl=60)
            >>> await users.set("1", {"email": "ada@example.com"})
            >>> await users.delete("1")
            True
            >>> await users.delete("1")
            False
        """
        return await self._manual_results.delete(self._entry_key(key).key)

    async def delete_many(self, keys: Iterable[str], /) -> int:
        """Delete the values of keys from the backend, in one call where it has one, as Redis does.

        Args:
            keys: the keys.

        Returns:
            How many values were stored, a key named twice counting once.

        Raises:
            BackendError: the backend failed.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> rates = AsyncCache(AsyncMemoryBackend()).values("rates", float, ttl=60)
            >>> await rates.set_many({"EUR": 1.08, "GBP": 1.27})
            >>> await rates.delete_many(["EUR", "GBP", "JPY"])
            2
        """
        return await self._manual_results.delete_many([self._entry_key(key).key for key in keys])

    async def invalidate_all(self, *, mode: Invalidation = Invalidation.HARD) -> None:
        """Make every one of these values a miss at once, whatever its key; no scan.

        Args:
            mode: as in Cache.invalidate_tags: SOFT leaves the results stale from now, not misses.

        Raises:
            TypeError: mode is no Invalidation.
            BackendError: the backend failed.

        Examples:
            The values of another name over the same cache stay.

            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> users = cache.values("users", dict[str, int], ttl=60)
            >>> teams = cache.values("teams", dict[str, int], ttl=60)
            >>> await users.set("1", {"id": 1})
            >>> await teams.set("1", {"id": 7})
            >>> await users.invalidate_all()
            >>> await users.get("1") is None
            True
            >>> await teams.get("1")
            {'id': 7}
        """
        validate_type("mode", mode, Invalidation)
        await self._manual_results.invalidate(self._keys.own_tag, mode)

    @override
    def __repr__(self) -> str:
        """Show the values by their name."""
        return f"{type(self).__name__}({self._name!r})"

    def _entry_key(self, key: str) -> EntryKey:
        return self._keys.entry_key((), {"key": parse_entry_key(key)})
