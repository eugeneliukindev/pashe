from __future__ import annotations

import contextlib
import functools
import time
import warnings
from typing import TYPE_CHECKING, Self, final, override

from pashe._internal.async_.backends.backend import AsyncBackend, AsyncScanningBackend
from pashe._internal.async_.backends.prefixed import AsyncPrefixedBackend
from pashe._internal.async_.cache.batch_cache import AsyncBatchCache
from pashe._internal.async_.cache.cached import AsyncCachedFunction, AsyncCachedSlot
from pashe._internal.async_.cache.cached_batch import AsyncCachedBatchFunction
from pashe._internal.async_.cache.entries import AsyncEntries
from pashe._internal.async_.cache.function_cache import AsyncFunctionCache
from pashe._internal.async_.cache.storage import AsyncStorage
from pashe._internal.async_.locks.locking import AsyncLoadLocks
from pashe._internal.async_.tasks import AsyncBackgroundTasks, acheck_load_timeout, validate_async
from pashe._internal.cache.call import CallReporter
from pashe._internal.cache.entry import EntryFormat
from pashe._internal.cache.policy import Policy
from pashe._internal.cache.value_types import batch_value_type, return_type
from pashe._internal.checks import FUNCTION, validate_item_types, validate_type
from pashe._internal.hooks import Hooks
from pashe._internal.keys import (
    OWN,
    CallKeys,
    KeyFormat,
    OwnTag,
    Template,
    qualified_name,
)
from pashe.codecs import Codec, JsonCodec
from pashe.compressors import Compressor, NoOpCompressor
from pashe.errors import BackendError, InvalidOptionsError, OneProcessWarning
from pashe.hooks import Failure, Operation
from pashe.options import Fallback, Invalidation, Load, Negative, Stale, Stampede, Store

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Hashable
    from types import TracebackType

    from pashe._internal.async_.cache.batch_cache import AsyncBatchFunction
    from pashe._internal.async_.cache.cached import AsyncCachedFunctionDecorator, AsyncCachedSlotDecorator
    from pashe._internal.async_.cache.cached_batch import AsyncCachedBatchFunctionDecorator
    from pashe._internal.async_.tasks import AsyncDecorator
    from pashe.hooks import Hook
    from pashe.options import TTL, Tags


@final
class AsyncCache:
    """Caches the results of functions in a backend.

    Entries and tags live in the backend, shared by every cache over it; shared loads live in
    memory. Locks and rate limits are AsyncLocks and AsyncRateLimiter, over the same backend or
    another. The cache of the other side, for the functions of that side over its
    backends, has the same methods: on the async side they are awaited.

    Examples:
        >>> from pashe import AsyncCache
        >>> from pashe.backends import AsyncMemoryBackend
        >>> cache = AsyncCache(AsyncMemoryBackend(), prefix="app:")
        >>> @cache(ttl=60, key="user:{user_id}")
        ... async def get_user(user_id: int) -> dict[str, int]:
        ...     return {"id": user_id}
        >>> await get_user(1)
        {'id': 1}
        >>> await cache.aclose()
    """

    __slots__ = (
        "_backend",
        "_background",
        "_clock",
        "_codec",
        "_compressor",
        "_fallback",
        "_hooks",
        "_key_format",
        "_load_locks",
        "_storage",
    )

    def __init__(  # noqa: WPS213 - a cache checks and wires every option it takes
        self,
        backend: AsyncBackend,
        /,
        *,
        prefix: str = "",
        codec: Codec = JsonCodec(),
        hooks: list[Hook] | tuple[Hook, ...] = (),
        fallback: Fallback[AsyncBackend] | None = None,
        compressor: Compressor = NoOpCompressor(),
        key_secret: str | bytes | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Create a cache over backend; closing the cache closes it and the fallback.

        Args:
            backend: where entries live.
            prefix: put in front of every key, the cache's own included, so services can share a
                backend. The cache keeps its own keys under ``prefix + "__"``: keys of yours must
                not start with ``"__"``.
            codec: the format of stored values.
            hooks: what the cache tells about itself, for metrics and logs: each Hook gets how
                every call was answered, and the errors the cache works around.
            fallback: where cached functions keep their results while the backend fails, and for
                how long: a Fallback over a backend of the side of the cache; none by default.
            compressor: shrinks stored values from its min_bytes; NoOpCompressor, which stores them as
                they are, by default.
            key_secret: the secret of ``{name:hmac}`` in the templates of keys and tags: the same
                for every cache over the backend, kept out of it, at least 16 bytes. Changing it makes
                every such key a miss.
            clock: wall-clock seconds, for tests.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: key_secret is shorter than 16 bytes, or Fallback.backend is backend.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> from pashe.options import Fallback
            >>> from pashe.compressors import GzipCompressor
            >>> from pashe.hooks import Failure, Hook
            >>> class PrintErrors(Hook):
            ...     def on_error(self, failure: Failure, /) -> None:
            ...         print(failure.operation, failure.error)
            >>> cache = AsyncCache(
            ...     AsyncMemoryBackend(),
            ...     prefix="app:",
            ...     hooks=[PrintErrors()],
            ...     fallback=Fallback(AsyncMemoryBackend()),
            ...     compressor=GzipCompressor(),
            ... )
        """
        validate_type("backend", backend, AsyncBackend)
        validate_type("prefix", prefix, str)
        validate_type("codec", codec, Codec)
        validate_type("fallback", fallback, Fallback | None)  # pyrefly: ignore[implicit-any-type-argument] - isinstance takes it bare
        if fallback is not None:
            validate_type("Fallback.backend", fallback.backend, AsyncBackend)
            if fallback.backend is backend:
                msg = "Fallback.backend is the backend of the cache: it fails with it, so give it one of its own"
                raise InvalidOptionsError(msg)
        validate_type("compressor", compressor, Compressor)
        validate_type("clock", clock, FUNCTION)

        self._backend = AsyncPrefixedBackend(backend, prefix)
        self._codec = codec
        self._hooks = Hooks(hooks, key_prefix=prefix)
        self._fallback = (  # under the prefix of the cache, as its backend is
            None if fallback is None else Fallback(AsyncPrefixedBackend(fallback.backend, prefix), ttl=fallback.ttl)
        )
        self._compressor = compressor
        self._key_format = KeyFormat(key_secret, owner=type(self).__name__)
        self._clock = clock

        self._background = AsyncBackgroundTasks()
        self._storage = AsyncStorage(self._backend, fallback=self._fallback, hooks=self._hooks)
        self._load_locks = AsyncLoadLocks(self._backend, hooks=self._hooks)

    def __call__(
        self,
        *,
        ttl: TTL,
        key: str | None = None,
        tags: Tags = (),
        stale: Stale = Stale(),
        stampede: Stampede = Stampede(),
        load: Load = Load(),
        store: Store = Store(),
        negative: Negative = Negative(),
    ) -> AsyncCachedFunctionDecorator:
        """Cache the results of a function, as ``@cache(ttl=60)``.

        The function is of the side of the cache. The result is decoded as its return annotation;
        without one, as what the codec reads back on its own. Every duration is seconds or a
        timedelta. The groups are in pashe.options; one left out takes its defaults.

        Args:
            ttl: how long a result is fresh: seconds or a timedelta; 0 keeps a result only for
                the stale windows. A function of the result computes it for each result, such as
                ``lambda token: token.expires_in - 60``; a result it gives a negative TTL is not
                stored and goes to on_error.
            key: a str.format template over the arguments by name, such as ``"user:{user_id}"``;
                by default the qualified name of the function and the repr of its arguments,
                which must then be str, int, float, bool, None, date, time, datetime, UUID,
                Decimal or enums of them. A field of a template takes the same, or any value
                with a digest, such as ``{filters:blake2b}``. A lambda needs one; functions of one
                name made by one factory share their keys without it.
            tags: templates like key; invalidate_tags of any of them makes the result a miss. A list
                or a tuple; a str is refused, as it would split into letters.
            stale: how long after the TTL a stale result still answers, and in which cases.
            stampede: how the callers of a key share its loads, and when they come:
                share_loads, lock_for, revalidate_early, jitter.
            load: how much a load may cost the source: how many run at once, and its timeout.
            store: which loaded results are stored; by default every one.
            negative: errors of the function that mean "there is no such data", kept as the answer for a
                while; by default Negative() keeps none.

        Returns:
            A decorator for a function of the side of the cache; it returns the cached function.

        Raises:
            InvalidOptionsError: the options cannot work together.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> from pashe.options import Stale
            >>> @cache(ttl=60, key="user:{user_id}", tags=["users"], stale=Stale(while_revalidate=30))
            ... async def get_user(user_id: int) -> dict[str, int]:
            ...     return {"id": user_id}
            >>> await get_user(1)
            {'id': 1}
        """
        policy = Policy.of(
            ttl=ttl,
            stale=stale,
            stampede=stampede,
            load=load,
            store=store,
            negative=negative,
            clock=self._clock,
        )
        acheck_load_timeout(policy.load.timeout)
        if stampede.lock_for and not self._backend.shared_by_processes:
            msg = (
                "Stampede.lock_for locks a load across processes, but the backend lives in this process "
                "alone, where share_loads already shares it: drop lock_for, or use a shared backend"
            )
            warnings.warn(msg, OneProcessWarning, stacklevel=2)

        key_template = self._key_format.parse_key(key)
        tag_templates = self._key_format.parse_tags(tags)

        def decorator[**P, R](function: Callable[P, Awaitable[R]], /) -> AsyncCachedFunction[P, R]:
            return AsyncCachedFunction(
                function,
                *self._keys_and_cache(function, policy, key_template=key_template, tag_templates=tag_templates),
            )

        return decorator

    def slot(
        self,
        *,
        ttl: TTL,
        key: str | None = None,
        tags: Tags = (),
    ) -> AsyncCachedSlotDecorator:
        """Keep values of yours that no function loads, as ``@cache.slot(ttl=600)``.

        For what one place writes and another reads later, such as a session, a one-time code or
        the result of a job: a miss is None, not a load. The function never runs: its parameters
        fill the templates, and its return annotation says what a value decodes as.

        Args:
            ttl: how long a value lives, as in ``@cache(...)``.
            key: a template over the arguments by name, as in ``@cache(...)``.
            tags: templates like key, as in ``@cache(...)``.

        Returns:
            A decorator for a function of the side of the cache; it returns the AsyncCachedSlot of the function.

        Raises:
            InvalidOptionsError: the options cannot work together.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache.slot(ttl=3600, key="session:{sid}", tags=["user:{user_id}"])
            ... async def session(sid: str, user_id: int) -> dict[str, str]:
            ...     raise NotImplementedError  # the function of a slot never runs
            >>> await session.set({"theme": "dark"}, "abc", 1)
            >>> await session.get("abc", 1)
            {'theme': 'dark'}
        """
        # a value is stored as a cached result is, with no load
        policy = Policy.of(
            ttl=ttl,
            stale=Stale(),
            stampede=Stampede(),
            load=Load(),
            store=Store(),
            negative=Negative(),
            clock=self._clock,
        )

        key_template = self._key_format.parse_key(key)
        tag_templates = self._key_format.parse_tags(tags)

        def decorator[**P, R](function: Callable[P, Awaitable[R]], /) -> AsyncCachedSlot[P, R]:
            return AsyncCachedSlot(
                function,
                *self._keys_and_cache(function, policy, key_template=key_template, tag_templates=tag_templates),
            )

        return decorator

    def batch(
        self,
        *,
        ttl: TTL,
        key: str | None = None,
        tags: Tags = (),
        stale: Stale = Stale(),
        stampede: Stampede = Stampede(),
        load: Load = Load(),
        store: Store = Store(),
    ) -> AsyncCachedBatchFunctionDecorator:
        """Cache the results of a batch function ``f(items: list[K]) -> dict[K, R]`` per item.

        A call reads every item in one backend call and calls the function once with the missing
        ones; items it leaves out are absent from the result and not stored.

        Args:
            ttl: as in ``@cache(...)``.
            key: a str.format template over the item, such as ``"user:{}"``; by default the
                qualified name of the function and the repr of the item.
            tags: templates over the item like key, such as ``["user:{}"]``: invalidate_tags of
                one makes the result of its item a miss, as of ``@cache(...)``.
            stale: its if_error: when the batch function raises, the stale results of its items
                answer, if each item has one, and the error goes to on_error. A batch waits for its
                load and reloads nothing in the background: while_revalidate and if_slow are refused.
            stampede: its jitter. A batch shares no loads and reloads nothing in the background:
                lock_for and revalidate_early are refused, share_loads unused.
            load: as in ``@cache(...)``; a batch is one load.
            store: as in ``@cache(...)``; slower_than is of the load of the whole batch.

        Returns:
            A decorator for a batch function of the side of the cache; it returns the cached batch
            function.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: the options cannot work together.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache.batch(ttl=60, key="user:{}")
            ... async def get_users(user_ids: list[int]) -> dict[int, dict[str, int]]:
            ...     return {user_id: {"id": user_id} for user_id in user_ids}
            >>> await get_users([1, 2])
            {1: {'id': 1}, 2: {'id': 2}}
        """
        policy = Policy.of_batch(
            ttl=ttl,
            stale=stale,
            stampede=stampede,
            load=load,
            store=store,
            clock=self._clock,
        )
        acheck_load_timeout(policy.load.timeout)

        key_template = self._key_format.parse_key(key)
        tag_templates = self._key_format.parse_tags(tags)

        def decorator[K: Hashable, R](function: AsyncBatchFunction[K, R], /) -> AsyncCachedBatchFunction[K, R]:
            validate_async(function, "cache", self)
            entry_format, reporter = self._format_and_reporter(
                qualified_name(function), policy, batch_value_type(function)
            )
            keys = self._key_format.item_keys(function, key_template, tag_templates)
            batch_cache = AsyncBatchCache[K, R](
                policy,
                storage=self._storage,
                entry_format=entry_format,
                reporter=reporter,
                hooks=self._hooks,
            )
            return AsyncCachedBatchFunction(function, keys, batch_cache)

        return decorator

    def entries[R](
        self,
        name: str,
        value_type: type[R],
        /,
        *,
        ttl: TTL,
        stale: Stale = Stale(),
        stampede: Stampede = Stampede(),
        load: Load = Load(),
        store: Store = Store(),
        negative: Negative = Negative(),
    ) -> AsyncEntries[R]:
        """Keep values found by keys of yours, as ``users = cache.entries("users", User, ttl=60)``.

        For code with no function to decorate: ``users.get_or_load(key, load)`` does what a call
        of a cached function does, with the same options. Make it once, as a decorator: calls of
        one AsyncEntries share their loads, and calls of two do not.

        Args:
            name: what the hooks name the entries by, as the name of a cached function; their
                invalidate_all makes a miss of every one of that name.
            value_type: what a value decodes as, such as ``User`` or ``dict[str, int]``.
            ttl: how long a value is fresh, as in ``@cache(...)``.
            stale: as in ``@cache(...)``.
            stampede: as in ``@cache(...)``.
            load: as in ``@cache(...)``.
            store: as in ``@cache(...)``.
            negative: as in ``@cache(...)``.

        Returns:
            The entries.

        Raises:
            InvalidOptionsError: the options cannot work together, or the codec cannot give
                value_type back.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> flags = cache.entries("flags", dict[str, bool], ttl=30)
            >>> await flags.set("checkout", {"new_flow": True})
            >>> await flags.get("checkout")
            {'new_flow': True}
        """
        validate_type("name", name, str)
        policy = Policy.of(
            ttl=ttl,
            stale=stale,
            stampede=stampede,
            load=load,
            store=store,
            negative=negative,
            clock=self._clock,
        )
        acheck_load_timeout(policy.load.timeout)
        entry_format, reporter = self._format_and_reporter(name, policy, value_type)
        function_cache = AsyncFunctionCache[R](
            policy,
            storage=self._storage,
            entry_format=entry_format,
            load_locks=self._load_locks,
            background=self._background,
            reporter=reporter,
            hooks=self._hooks,
            key_prefix=self._backend.prefix,
        )
        return AsyncEntries(name, function_cache)

    def fill(
        self,
        template: str,
        /,
        *args: object,
        **kwargs: object,
    ) -> str:
        """Return template filled as the cache fills its keys and tags, with the same digests.

        The result has no prefix of the cache: a tag, such as ``"user:{email:hmac}"``, goes to
        invalidate_tags as it is, and a key is found in the backend under the prefix.

        Args:
            template: a template, such as ``"user:{email:hmac}"``.
            *args: the values of ``{}`` and ``{0}``.
            **kwargs: the values of ``{name}``.

        Returns:
            The filled template.

        Raises:
            InvalidOptionsError: the template names an unknown digest, or hmac without a secret.
            TypeError: a value has no canonical form to hash.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend(), key_secret="a secret of sixteen bytes or more")
            >>> cache.fill("user:{email:hmac}", email="ada@example.com")
            'user:...'
            >>> cache.fill("user:{email:hmac}", email="ada@example.com") == cache.fill(
            ...     "user:{email:hmac}", email="ada@example.com"
            ... )
            True
        """
        validate_type("template", template, str)
        return self._key_format.parse_template(template).render(args, kwargs)

    async def invalidate_tags(self, *tags: str, invalidation: Invalidation = Invalidation.HARD) -> None:
        """Make every result stored with one of tags a miss: two calls to the backend per tag, no scan.

        Args:
            *tags: the tags, as the templates of ``tags=`` filled in.
            invalidation: HARD makes the results misses; SOFT makes them stale, so
                Stale.while_revalidate answers them while each reloads in the background.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            BackendError: the backend failed: the tags are not invalidated.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache(ttl=60, tags=["user:{user_id}"])
            ... async def get_user(user_id: int) -> dict[str, int]:
            ...     return {"id": user_id}
            >>> await cache.invalidate_tags("user:1")
        """
        validate_item_types("tags", tags, str)
        validate_type("invalidation", invalidation, Invalidation)
        await self._storage.invalidate_tags(tags, invalidation=invalidation)

    async def invalidate_all(self) -> None:
        """Make every result and value of the cache a miss at once: one generation in the backend, no scan.

        The entries stay in the backend until their TTL ends; locks and rate limits are not entries
        and stay as they are.

        Raises:
            BackendError: the backend failed.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache(ttl=60)
            ... async def get_user(user_id: int) -> dict[str, int]:
            ...     return {"id": user_id}
            >>> await cache.invalidate_all()
        """
        await self._storage.invalidate_tags((OwnTag.ALL,))

    async def delete_all(self, *, starting_with: str = "") -> int:
        """Delete every entry of the cache from the backend now, to free its space; a scan of every key.

        invalidate_all makes the entries misses at once, and they take space until their TTL
        ends; this removes them. The keys of the cache's own, such as its locks and rate limits,
        stay. An entry stored meanwhile may stay or go.

        Args:
            starting_with: only the entries whose key starts with it, after the prefix of the
                cache, such as ``"report:"``; "" is every entry.

        Returns:
            How many keys were removed.

        Raises:
            TypeError: the backend cannot find its keys, as a memcached or a near cache cannot.
            InvalidOptionsError: starting_with starts with ``"__"``, as the keys of the cache's own do.
            BackendError: the backend failed; the keys removed before stay removed.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend(), prefix="shop:")
            >>> @cache(ttl=60, key="report:{day}")
            ... async def report(day: str) -> int:
            ...     return 1
            >>> await report("monday")
            1
            >>> await cache.delete_all(starting_with="report:")
            1
        """
        validate_type("starting_with", starting_with, str)
        backend, prefix = self._backend.backend, self._backend.prefix
        if not isinstance(backend, AsyncScanningBackend):
            msg = f"{type(backend).__name__} cannot find its keys: delete_all needs a subclass of {AsyncScanningBackend.__name__}"
            raise TypeError(msg)
        if starting_with.startswith(OWN):
            msg = f"starting_with is {starting_with!r}: the keys of the cache's own start with {OWN!r}"
            raise InvalidOptionsError(msg)
        return await backend.delete_starting_with(prefix + starting_with, sparing=prefix + OWN)

    def invalidates(
        self,
        *,
        tags: Tags,
        after: Callable[[Callable[[], Awaitable[None]]], object] | None = None,
    ) -> AsyncDecorator:
        """Invalidate tags after every call of a function that writes, as invalidate_tags would.

        The tags are filled from the arguments of each call, as those of ``@cache(...)``, and
        invalidated whether the call returns or raises: a write that raised may have changed data
        all the same, and a needless miss costs less than a stale result. An error of the backend
        goes to on_error, so the call returns or raises as it would without the decorator.

        Args:
            tags: templates like those of ``tags=``, such as ``["user:{user_id}"]``; a list or a tuple.
            after: when to invalidate: the call gives it the invalidation, which raises nothing, to
                run later or never, such as ``transaction.on_commit`` of Django; None runs it as
                the call ends.

        Returns:
            A decorator for a function of the side of the cache; it raises InvalidOptionsError
            for a template that names no parameter of the function.

        Raises:
            TypeError: tags is not a list or a tuple of str, or after is not callable.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> @cache(ttl=60, tags=["user:{user_id}"])
            ... async def get_user(user_id: int) -> dict[str, int]:
            ...     return {"id": user_id}
            >>> @cache.invalidates(tags=["user:{user_id}"])
            ... async def rename_user(user_id: int, name: str) -> str:
            ...     return name
            >>> await rename_user(1, "Ada")
            'Ada'
        """
        tag_templates = self._key_format.parse_tags(tags)
        validate_type("after", after, FUNCTION | None)

        def decorator[**P, R](function: Callable[P, Awaitable[R]], /) -> Callable[P, Awaitable[R]]:
            validate_async(function, "decorate", self)
            keys = self._key_format.tag_keys(function, tag_templates)

            @functools.wraps(function)
            async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                filled = keys.tags(args, kwargs)
                try:
                    return await function(*args, **kwargs)
                finally:  # a write that raised may have changed data all the same
                    if after is None:
                        await self._invalidate_after_write(filled)  # noqa: WPS220 - a finally of a wrapper of a decorator
                    else:
                        after(functools.partial(self._invalidate_after_write, filled))  # noqa: WPS220 - as above

            return wrapper

        return decorator

    async def ping(self) -> None:
        """Check that the backend is reachable.

        Raises:
            BackendError: the backend cannot be reached.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> await cache.ping()
        """
        await self._backend.ping()

    async def aclose(self) -> None:
        """Wait for the background reloads, then close the backend and the fallback.

        The cache owns what it was given, as a backend owns its client. Each part is closed even
        when one before it fails or the call is cancelled; the error of the last one that failed is raised.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> await cache.aclose()
        """
        async with contextlib.AsyncExitStack() as closing:  # run in reverse: background, backend, fallback
            if self._fallback is not None:
                closing.push_async_callback(self._fallback.backend.aclose)
            closing.push_async_callback(self._backend.aclose)
            closing.push_async_callback(self._background.aclose)

    @override
    def __repr__(self) -> str:
        """Show the backend and the prefix of the cache."""
        backend, prefix = self._backend.backend, self._backend.prefix
        return f"{type(self).__name__}({backend!r}, prefix={prefix!r})"

    async def __aenter__(self) -> Self:
        """Enter a block that closes the cache and its backend when it ends, an error included.

        Returns:
            The cache itself.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> async with AsyncCache(AsyncMemoryBackend()) as cache:
            ...
            ...     @cache(ttl=60, key="user:{user_id}")
            ...     async def get_user(user_id: int) -> dict[str, int]:
            ...         return {"id": user_id}
            ...
            ...     await get_user(1)
            {'id': 1}
        """
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the cache."""
        await self.aclose()

    def _keys_and_cache[R](
        self,
        function: Callable[..., Awaitable[R]],
        policy: Policy,
        *,
        key_template: Template | None,
        tag_templates: tuple[Template, ...],
    ) -> tuple[CallKeys, AsyncFunctionCache[R]]:
        """What a cached function or a value of function finds and keeps its results with."""
        validate_async(function, "cache", self)
        keys = self._key_format.call_keys(function, key_template, tag_templates)
        entry_format, reporter = self._format_and_reporter(qualified_name(function), policy, return_type(function))
        function_cache = AsyncFunctionCache[R](
            policy,
            storage=self._storage,
            entry_format=entry_format,
            load_locks=self._load_locks,
            background=self._background,
            reporter=reporter,
            hooks=self._hooks,
            key_prefix=self._backend.prefix,
        )
        return keys, function_cache

    def _format_and_reporter(
        self,
        name: str,
        policy: Policy,
        value_type: object,
    ) -> tuple[EntryFormat, CallReporter]:
        """How the results named name are stored and reported; value_type is of a result, or of an item of a batch."""
        self._codec.validate(value_type)  # a type the codec gives back as another one is refused when decorated
        entry_format = EntryFormat(
            policy, value_type, codec=self._codec, compressor=self._compressor, hooks=self._hooks
        )
        reporter = CallReporter(name, policy.stale, hooks=self._hooks, clock=self._clock)
        return entry_format, reporter

    async def _invalidate_after_write(self, tags: tuple[str, ...]) -> None:
        """A failing backend goes to on_error: the write returns or raises as it would without it."""
        try:
            await self._storage.invalidate_tags(tags)
        except BackendError as error:
            for tag in tags:  # each with its prefix, as the backend keeps it
                self._hooks.on_error(Failure(Operation.INVALIDATE, tag, error))
