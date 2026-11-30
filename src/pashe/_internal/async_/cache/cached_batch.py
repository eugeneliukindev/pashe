from __future__ import annotations

import functools
from typing import TYPE_CHECKING, Protocol, final, override

from pashe._internal.checks import validate_type
from pashe._internal.keys.function import function_tag
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Hashable, Iterable, Mapping

    from pashe._internal.async_.cache.batch_calls import AsyncBatchCalls, AsyncBatchFunction
    from pashe._internal.async_.cache.manual_results import AsyncManualResults
    from pashe._internal.keys.function import EntryKey, EntryKeys


class AsyncCachedBatchFunctionDecorator(Protocol):
    """What ``@cache.batch(...)`` returns: a decorator that caches every item of a batch function on its own."""

    def __call__[K: Hashable, R](self, function: AsyncBatchFunction[K, R], /) -> AsyncCachedBatchFunction[K, R]:
        """Cache the items function loads: it takes a list of items and returns a dict of those it found."""
        ...


@final
class AsyncCachedBatchFunction[K: Hashable, R]:
    """A function of a batch, ``f(items) -> {item: value}``, whose results are cached per item.

    A call reads every item in one backend call and calls the function once with the missing ones.
    ``get``, ``set``, ``refresh`` and ``delete`` take items too, as a call does.

    Examples:
        >>> from pashe import AsyncCache
        >>> from pashe.backends import AsyncMemoryBackend
        >>> cache = AsyncCache(AsyncMemoryBackend())
        >>> @cache.batch(ttl=60, key="user:{}")
        ... async def get_users(user_ids: list[int]) -> dict[int, dict[str, int]]:
        ...     return {user_id: {"id": user_id} for user_id in user_ids if user_id > 0}
        >>> await get_users([1, 2])
        {1: {'id': 1}, 2: {'id': 2}}
    """

    __slots__ = ("__dict__", "_calls", "_function", "_keys", "_manual_results")

    def __init__(
        self,
        function: AsyncBatchFunction[K, R],
        keys: EntryKeys,
        *,
        manual_results: AsyncManualResults[R],
        calls: AsyncBatchCalls[K, R],
    ) -> None:
        """Made by the batch decorator of a cache, not by hand.

        Args:
            function: the batch function whose results are cached per item.
            keys: builds the key and the tags of an item.
            manual_results: reads and writes the results in the backend.
            calls: answers the items from the backend or by calling the function.
        """
        self._function = function
        self._keys = keys
        self._manual_results = manual_results
        self._calls = calls

        functools.update_wrapper(self, function)

    async def __call__(self, items: Iterable[K], /) -> dict[K, R]:
        """Return the results of items: cached, or loaded in one call of the function.

        Args:
            items: the items, each with a key of its own.

        Returns:
            The result of every item the function returned; items it left out are absent and
            not cached.

        Raises:
            TypeError: items is not iterable, or an item cannot be a part of a key without a template.
            LoadTimeoutError: the load of the batch ran past Load.timeout.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache.batch(ttl=60, key="user:{}")
            ... async def get_users(user_ids: list[int]) -> dict[int, dict[str, int]]:
            ...     return {user_id: {"id": user_id} for user_id in user_ids if user_id > 0}
            >>> await get_users([0, 1])
            {1: {'id': 1}}
        """
        return await self._calls.get_or_load(self._entry_keys(items), self._function)

    async def get(self, items: Iterable[K], /) -> dict[K, R]:
        """Return the fresh results of items, loading nothing, in one read of the backend.

        Args:
            items: the items.

        Returns:
            The result of every item that has a fresh one; an item with none is left out.

        Raises:
            BackendError: the backend failed, and the cache has no fallback to answer.
            NotFoundError: a cached function that shares the keys of the items keeps a "not found" for one.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache.batch(ttl=60, key="user:{}")
            ... async def get_users(user_ids: list[int]) -> dict[int, dict[str, int]]:
            ...     return {user_id: {"id": user_id} for user_id in user_ids if user_id > 0}
            >>> await get_users([1])
            {1: {'id': 1}}
            >>> await get_users.get([1, 2])
            {1: {'id': 1}}
        """
        entry_keys = self._entry_keys(items)
        fresh = await self._manual_results.get_many(list(entry_keys.values()))
        return {item: fresh[entry_key.key] for item, entry_key in entry_keys.items() if entry_key.key in fresh}

    async def set(self, values: Mapping[K, R], /) -> None:
        """Store each value as the result of its item, with the TTL and the tags of the decorator, in one write.

        A value Store.when rejects deletes the stored one instead.

        A load of the same key that runs in this process stores nothing over it. One that runs in another
        process may: after a write to the source, invalidate a tag, which reaches the loads of every process.

        Args:
            values: the results to store, by their items.

        Raises:
            BackendError: the backend failed, and the cache has no fallback to keep them.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache.batch(ttl=60, key="user:{}")
            ... async def get_users(user_ids: list[int]) -> dict[int, dict[str, int]]:
            ...     return {user_id: {"id": user_id} for user_id in user_ids if user_id > 0}
            >>> await get_users.set({1: {"id": 7}})
            >>> await get_users([1])
            {1: {'id': 7}}
        """
        by_entry_key = {self._keys.entry_key((item,), {}): value for item, value in values.items()}
        await self._manual_results.set_many(by_entry_key)

    async def refresh(self, items: Iterable[K], /) -> dict[K, R]:
        """Call the function with items and cache what it returns, whatever is cached.

        An error of the function leaves the cached results alone; the result of an item the function
        leaves out, or one the policy does not store, such as one Store.when rejects, is deleted.

        Args:
            items: the items; with none, the function is not called.

        Returns:
            The new result of every item the function returned.

        Raises:
            BackendError: the backend failed as it deleted a result.
            LoadTimeoutError: the load of the batch ran past Load.timeout.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache.batch(ttl=60, key="user:{}")
            ... async def get_users(user_ids: list[int]) -> dict[int, dict[str, int]]:
            ...     return {user_id: {"id": user_id} for user_id in user_ids if user_id > 0}
            >>> await get_users.refresh([1])
            {1: {'id': 1}}
        """
        return await self._calls.refresh(self._entry_keys(items), self._function)

    async def delete(self, items: Iterable[K], /) -> int:
        """Delete the cached results of items from the backend, in one call where it has one, as Redis does.

        A load that runs in another process may store them again, as of set.

        Args:
            items: the items.

        Returns:
            How many results were cached, an item named twice counting once.

        Raises:
            BackendError: the backend failed.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache.batch(ttl=60, key="user:{}")
            ... async def get_users(user_ids: list[int]) -> dict[int, dict[str, int]]:
            ...     return {user_id: {"id": user_id} for user_id in user_ids if user_id > 0}
            >>> await get_users([1])
            {1: {'id': 1}}
            >>> await get_users.delete([1, 2])
            1
        """
        return await self._manual_results.delete_many([entry_key.key for entry_key in self._entry_keys(items).values()])

    async def invalidate_all(self, *, invalidation: Invalidation = Invalidation.HARD) -> None:
        """Make the cached result of every item a miss at once; no scan, the entries go with their TTL.

        Args:
            invalidation: how the results become old: Invalidation.HARD, misses at once, by
                default; SOFT, stale, so Stale.if_error still answers with them.

        Raises:
            TypeError: invalidation is not an Invalidation.
            BackendError: the backend failed.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache.batch(ttl=60, key="user:{}")
            ... async def get_users(user_ids: list[int]) -> dict[int, dict[str, int]]:
            ...     return {user_id: {"id": user_id} for user_id in user_ids if user_id > 0}
            >>> await get_users([1])
            {1: {'id': 1}}
            >>> await get_users.invalidate_all()
        """
        validate_type("invalidation", invalidation, Invalidation)
        await self._manual_results.invalidate(function_tag(self._function), invalidation)

    @override
    def __repr__(self) -> str:
        """Show the batch function, by its qualified name."""
        return f"{type(self).__name__}({getattr(self._function, '__qualname__', self._function)})"

    def _entry_keys(self, items: Iterable[K]) -> dict[K, EntryKey]:
        return {item: self._keys.entry_key((item,), {}) for item in items}
