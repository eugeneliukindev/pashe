from __future__ import annotations

import functools
from typing import TYPE_CHECKING, Concatenate, Protocol, Self, final, overload, override

from pashe._internal.checks import validate_type
from pashe._internal.keys.function import function_tag
from pashe.options import Invalidation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping, Sequence

    from pashe._internal.async_.cache.function_calls import AsyncFunctionCalls, AsyncLoad
    from pashe._internal.async_.cache.manual_results import AsyncManualResults
    from pashe._internal.keys.function import EntryKey, EntryKeys


class AsyncCachedFunctionDecorator(Protocol):
    """What ``@cache(...)`` returns: a decorator that caches the results of a function."""

    def __call__[**P, R](self, function: Callable[P, Awaitable[R]], /) -> AsyncCachedFunction[P, R]:
        """Cache the results of function, of the side of the cache."""
        ...


@final
class AsyncCachedFunction[**P, R]:
    """A function whose results are cached: call it as the function.

    ``get``, ``set`` and ``delete`` find its entry by the same arguments, and ``refresh`` loads it again. A method can be cached too; ``self`` and
    ``cls`` are left out of the default key, so name the instance in the template when the
    result depends on it, such as ``"user:{self.id}"``. There is no ``touch`` or ``add``, as of
    values: the result of a call can always be loaded again, with ``refresh``.

    Examples:
        >>> from pashe import AsyncCache
        >>> from pashe.backends import AsyncMemoryBackend
        >>> cache = AsyncCache(AsyncMemoryBackend())
        >>> @cache(ttl=60, key="user:{user_id}")
        ... async def get_user(user_id: int) -> dict[str, int]:
        ...     return {"id": user_id}
        >>> await get_user(1)
        {'id': 1}
        >>> await get_user.delete(1)
        True
    """

    __slots__ = ("__dict__", "_calls", "_function", "_instance", "_keys", "_manual_results")

    def __init__(
        self,
        function: Callable[P, Awaitable[R]],
        keys: EntryKeys,
        *,
        manual_results: AsyncManualResults[R],
        calls: AsyncFunctionCalls[R],
        instance: object | None = None,
    ) -> None:
        """Made by ``@cache(...)``, not by hand.

        Args:
            function: the function to cache the results of.
            keys: builds the key and the tags of a call.
            manual_results: reads and writes the results in the backend.
            calls: answers from the cache, or calls the function.
            instance: the instance a method was read from.
        """
        self._function = function
        self._keys = keys
        self._manual_results = manual_results
        self._calls = calls
        self._instance = instance
        functools.update_wrapper(self, function)

    async def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R:
        """Return the cached result of the call, or call the function and cache what it returns.

        Args:
            *args: the arguments of the function.
            **kwargs: the keyword arguments of the function.

        Returns:
            The result, decoded as the return annotation of the function.

        Raises:
            NotFoundError: the function raised one of Negative.on, now or when it was cached.
            TypeError: the arguments do not fit the function, or one cannot be a part of a key
                without a template.
            LoadTimeoutError: the load ran past Load.timeout.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache(ttl=60, key="user:{user_id}")
            ... async def get_user(user_id: int) -> dict[str, int]:
            ...     return {"id": user_id}
            >>> await get_user(1)
            {'id': 1}
        """
        return await self._calls.get_or_load(self._entry_key(args, kwargs), self._load(args, kwargs))

    async def get(self, *args: P.args, **kwargs: P.kwargs) -> R | None:
        """Return the fresh result of the call, loading nothing.

        Args:
            *args: the arguments of the function.
            **kwargs: the keyword arguments of the function.

        Returns:
            The result, decoded as the return annotation of the function; None if none is fresh, and for
            a cached None too.

        Raises:
            BackendError: the backend failed, and the cache has no fallback to answer.
            NotFoundError: the cache keeps a "not found" for the call, as Negative says.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache(ttl=60, key="user:{user_id}")
            ... async def get_user(user_id: int) -> dict[str, int]:
            ...     return {"id": user_id}
            >>> await get_user.get(1) is None
            True
        """
        return await self._manual_results.get(self._entry_key(args, kwargs))

    async def set(
        self,
        value: R,
        /,
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> None:
        """Store value as the result of the call, with the TTL and the tags of the decorator.

        A value Store.when rejects deletes the stored one instead.

        A load of the same key that runs in this process stores nothing over it. One that runs in another
        process may: after a write to the source, invalidate a tag, which reaches the loads of every process.

        Args:
            value: the result to store.
            *args: the arguments of the function.
            **kwargs: the keyword arguments of the function.

        Raises:
            BackendError: the backend failed, and the cache has no fallback to keep it.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache(ttl=60, key="user:{user_id}")
            ... async def get_user(user_id: int) -> dict[str, int]:
            ...     return {"id": user_id}
            >>> await get_user.set({"id": 1}, 1)
        """
        await self._manual_results.set(self._entry_key(args, kwargs), value)

    async def refresh(self, *args: P.args, **kwargs: P.kwargs) -> R:
        """Call the function and cache its result whatever is cached, as after the data changed.

        An error of the function leaves the cached result alone; a result the policy does not store, such
        as one Store.when rejects, deletes it.

        Args:
            *args: the arguments of the function.
            **kwargs: the keyword arguments of the function.

        Returns:
            The new result.

        Raises:
            LoadTimeoutError: the load ran past Load.timeout.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache(ttl=60, key="user:{user_id}")
            ... async def get_user(user_id: int) -> dict[str, int]:
            ...     return {"id": user_id}
            >>> await get_user.refresh(1)
            {'id': 1}
        """
        return await self._calls.refresh(self._entry_key(args, kwargs), self._load(args, kwargs))

    async def delete(self, *args: P.args, **kwargs: P.kwargs) -> bool:
        """Delete the stored result of the call from the backend.

        A load that runs in another process may store it again, as of set.

        Args:
            *args: the arguments of the function.
            **kwargs: the keyword arguments of the function.

        Returns:
            Whether there was a stored result.

        Raises:
            BackendError: the backend failed.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache(ttl=60, key="user:{user_id}")
            ... async def get_user(user_id: int) -> dict[str, int]:
            ...     return {"id": user_id}
            >>> await get_user.set({"id": 1}, 1)
            >>> await get_user.delete(1), await get_user.delete(1)
            (True, False)
        """
        return await self._manual_results.delete(self._entry_key(args, kwargs).key)

    async def invalidate_all(self, *, invalidation: Invalidation = Invalidation.HARD) -> None:
        """Make every result stored for the function a miss at once, whatever its arguments; no scan.

        The entries stay in the backend until their TTL ends. It reaches the entries every process
        stored, as it bumps one version in the backend.

        Args:
            invalidation: how the results become old: Invalidation.HARD, misses at once, by
                default; SOFT, stale, as of invalidate_tags.

        Raises:
            TypeError: invalidation is not an Invalidation.
            BackendError: the backend failed.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache(ttl=60, key="user:{user_id}")
            ... async def get_user(user_id: int) -> dict[str, int]:
            ...     return {"id": user_id}
            >>> await get_user.set({"id": 1}, 1)
            >>> await get_user.invalidate_all()
            >>> await get_user.get(1) is None
            True
        """
        validate_type("invalidation", invalidation, Invalidation)
        await self._manual_results.invalidate(function_tag(self._function), invalidation)

    @overload
    def __get__(self, instance: None, owner: type[object]) -> Self: ...

    @overload
    def __get__[S, **Q](
        self: AsyncCachedFunction[Concatenate[S, Q], R],
        instance: S,
        owner: type[object],
    ) -> AsyncCachedFunction[Q, R]: ...

    def __get__(self, instance: object, owner: type[object]) -> object:
        """Bind a cached method to its instance, as a function would be."""
        if instance is None:
            return self
        return AsyncCachedFunction(
            self._function,
            self._keys,
            manual_results=self._manual_results,
            calls=self._calls,
            instance=instance,
        )

    @override
    def __repr__(self) -> str:
        """Show the function, by its qualified name."""
        return f"{type(self).__name__}({getattr(self._function, '__qualname__', self._function)})"

    def _entry_key(self, args: Sequence[object], kwargs: Mapping[str, object]) -> EntryKey:
        return self._keys.entry_key(self._full(args), kwargs)

    def _load(self, args: Sequence[object], kwargs: Mapping[str, object]) -> AsyncLoad[R]:
        function: Callable[..., Awaitable[R]] = self._function
        return functools.partial(function, *self._full(args), **kwargs)

    def _full(self, args: Sequence[object]) -> Sequence[object]:
        return args if self._instance is None else (self._instance, *args)
