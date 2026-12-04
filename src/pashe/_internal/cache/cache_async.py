from __future__ import annotations

import contextlib
import functools
import time
import warnings
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Self, final, override

from pashe._internal.backends.backend_async import AsyncBackend
from pashe._internal.backends.keyspace_async import AsyncKeyspaceBackend
from pashe._internal.cache.answer import CallReporter
from pashe._internal.cache.background_refresh_async import AsyncBackgroundRefresh
from pashe._internal.cache.background_tasks_async import AsyncBackgroundTasks
from pashe._internal.cache.batch_calls_async import AsyncBatchCalls
from pashe._internal.cache.cached_async import AsyncCachedFunction
from pashe._internal.cache.cached_batch_async import AsyncCachedBatchFunction
from pashe._internal.cache.call_results_async import AsyncCallResults
from pashe._internal.cache.entry_codec import EntryCodec
from pashe._internal.cache.function_calls_async import AsyncFunctionCalls
from pashe._internal.cache.local_writes_async import AsyncLocalWrites
from pashe._internal.cache.manual_results_async import AsyncManualResults
from pashe._internal.cache.payload_codec import DEFAULT_ENCODING, Encoding, PayloadCodec
from pashe._internal.cache.policy import Policy
from pashe._internal.cache.storage_async import AsyncStorage
from pashe._internal.cache.values_async import AsyncValues
from pashe._internal.checks import validate_item_types, validate_type
from pashe._internal.hooks import Hooks
from pashe._internal.keys.layout import OWN, OwnTag
from pashe._internal.keys.templates import Templates, qualified_name
from pashe._internal.locks.leases_async import AsyncLeases
from pashe._internal.side_async import avalidate_load_timeout, validate_async
from pashe._internal.types.results import item_result_type, return_type
from pashe.errors import BackendError, InvalidOptionsError, OneProcessWarning
from pashe.hooks import ErrorEvent, Operation
from pashe.options import Fallback, Invalidation, Load, NotFound, Stale, Stampede, Store

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Hashable
    from types import TracebackType

    from pashe._internal.cache.batch_calls_async import AsyncBatchFunction
    from pashe._internal.cache.cached_async import AsyncCachedFunctionDecorator
    from pashe._internal.cache.cached_batch_async import AsyncCachedBatchFunctionDecorator
    from pashe._internal.side_async import AsyncDecorator
    from pashe.ciphers import Cipher
    from pashe.codecs import Codec
    from pashe.compressors import Compressor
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
        >>> await cache.close()
    """

    __slots__ = (
        "_backend",
        "_background",
        "_clock",
        "_defaults",
        "_encoding",
        "_fallback",
        "_hooks",
        "_lease_backend",
        "_leases",
        "_local_writes",
        "_storage",
        "_templates",
    )

    def __init__(  # noqa: PLR0913, WPS211, WPS213 - a cache checks and wires every option it takes
        self,
        backend: AsyncBackend,
        /,
        *,
        prefix: str = "",
        ttl: TTL | None = None,
        stale: Stale = Stale(),
        stampede: Stampede = Stampede(),
        load: Load = Load(),
        store: Store = Store(),
        not_found: NotFound = NotFound(),
        codec: Codec | None = None,
        compressor: Compressor | None = None,
        cipher: Cipher | None = None,
        hooks: list[Hook] | tuple[Hook, ...] = (),
        fallback: Fallback[AsyncBackend] | None = None,
        hmac_key: str | bytes | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Create a cache over backend; closing the cache closes it and the fallback.

        Args:
            backend: where entries live.
            prefix: put in front of every key, the cache's own included, so services can share a
                backend. The cache stores its own keys under ``prefix + "__"``: keys of yours must
                not start with ``"__"``.
            ttl: the ttl of every cached function and values that give none; none by default, so each gives one.
            stale: the Stale of every cached function and values that give none.
            stampede: the Stampede of every cached function and values that give none.
            load: the Load of every cached function and values that give none.
            store: the Store of every cached function and values that give none.
            not_found: the NotFound of every cached function and values that give none; a batch takes none.
            codec: the format of stored values; JSONCodec by default.
            compressor: shrinks stored values from its min_bytes; NoOpCompressor, which stores them as
                they are, by default.
            cipher: encrypts stored values, each for its key, after they are compressed; NoOpCipher,
                which stores them as they are, by default. Changing it makes every value a miss.
            hooks: what the cache tells about itself, for metrics and logs: each Hook gets how
                every call was answered, and the errors the cache works around.
            fallback: where cached functions store their results while the backend fails, and for
                how long: a Fallback over a backend of the side of the cache; none by default.
            hmac_key: the secret of ``{name:hmac}`` in the templates of keys and tags: the same
                for every cache over the backend, kept out of it, at least 16 bytes. Changing it makes
                every such key a miss.
            clock: wall-clock seconds, for tests.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: hmac_key is shorter than 16 bytes, or Fallback.backend is backend.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> from pashe.options import Fallback
            >>> from pashe.compressors import GzipCompressor
            >>> from pashe.hooks import ErrorEvent, Hook
            >>> class PrintErrors(Hook):
            ...     def on_error(self, event: ErrorEvent, /) -> None:
            ...         print(event.operation, event.error)
            >>> cache = AsyncCache(
            ...     AsyncMemoryBackend(),
            ...     prefix="app:",
            ...     compressor=GzipCompressor(),
            ...     hooks=[PrintErrors()],
            ...     fallback=Fallback(AsyncMemoryBackend()),
            ... )

            A cache gives its functions the options they leave out:

            >>> from pashe.options import Stale
            >>> cache = AsyncCache(AsyncMemoryBackend(), ttl=300, stale=Stale(while_revalidate=60))
            >>> @cache(key="user:{user_id}")
            ... async def get_user(user_id: int) -> dict[str, int]:
            ...     return {"id": user_id}
            >>> @cache(ttl=60, key="rate:{currency}")
            ... async def get_rate(currency: str) -> float:
            ...     return 1.08
        """
        validate_type("backend", backend, AsyncBackend)
        if fallback is not None:
            validate_type("Fallback.backend", fallback.backend, AsyncBackend)
            if fallback.backend is backend:
                msg = "Fallback.backend is the backend of the cache: it fails with it, so give it one of its own"
                raise InvalidOptionsError(msg)

        owner = type(self).__name__
        self._backend = AsyncKeyspaceBackend(backend, prefix, owner=owner)
        self._encoding = DEFAULT_ENCODING.override(codec=codec, compressor=compressor, cipher=cipher)
        self._hooks = Hooks(hooks, key_prefix=prefix)
        self._fallback = (
            None
            if fallback is None
            else Fallback(AsyncKeyspaceBackend(fallback.backend, prefix, owner=owner), ttl=fallback.ttl)
        )
        self._templates = Templates(hmac_key, owner=type(self).__name__, prefix=prefix)
        self._clock = clock
        self._defaults = _Defaults(ttl=ttl, stale=stale, stampede=stampede, load=load, store=store, not_found=not_found)

        self._background = AsyncBackgroundTasks()
        self._storage = AsyncStorage(self._backend, fallback=self._fallback, hooks=self._hooks)
        self._local_writes = AsyncLocalWrites(self._storage, clock=self._clock)
        self._lease_backend = AsyncKeyspaceBackend(backend.without_copies, prefix, owner=owner)
        self._leases = AsyncLeases(self._lease_backend, hooks=self._hooks)

    def __call__(  # noqa: PLR0913, WPS211 - every option of a cached function, each by its name
        self,
        *,
        ttl: TTL | None = None,
        key: str | None = None,
        tags: Tags = (),
        stale: Stale | None = None,
        stampede: Stampede | None = None,
        load: Load | None = None,
        store: Store | None = None,
        not_found: NotFound | None = None,
        codec: Codec | None = None,
        compressor: Compressor | None = None,
        cipher: Cipher | None = None,
    ) -> AsyncCachedFunctionDecorator:
        """Cache the results of a function, as ``@cache(ttl=60)``.

        The function is of the side of the cache. The result is decoded as its return annotation;
        without one, as what the codec reads back on its own. Every duration is seconds or a
        timedelta. The groups are in pashe.options; one left out takes that of the cache.

        Args:
            ttl: how long a result is fresh: seconds or a timedelta, that of the cache when left out; 0 keeps a
                result only for the stale windows. A function of the result computes it for each result, such as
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
                share_loads, lock_ttl, refresh_early, jitter.
            load: how much a load may cost the source: how many run at once, and its timeout.
            store: which loaded results are stored; by default every one.
            not_found: errors of the function that mean "there is no such data", kept as the answer for a
                while; that of the cache by default, which stores none unless the cache was given one.
            codec: the format of its results, in place of the cache's; None takes the cache's, for each of the three.
            compressor: shrinks its results, in place of the cache's; NoOpCompressor() leaves them as they are.
            cipher: encrypts its results, in place of the cache's; NoOpCipher() leaves them readable.

        Returns:
            A decorator for a function of the side of the cache; it returns the cached function.

        Raises:
            InvalidOptionsError: the options cannot work together, or neither the decorator nor the cache gives a ttl.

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
        policy = self._defaults.policy(
            ttl=ttl, stale=stale, stampede=stampede, load=load, store=store, not_found=not_found
        )
        avalidate_load_timeout(policy.load.timeout)
        encoding = self._encoding.override(codec=codec, compressor=compressor, cipher=cipher)

        if policy.stampede.lock_ttl and not self._backend.shared_by_processes:
            msg = (
                "Stampede.lock_ttl locks a load across processes, but the backend lives in this process "
                "alone, where share_loads already shares it: drop lock_ttl, or use a shared backend"
            )
            warnings.warn(msg, OneProcessWarning, stacklevel=2)

        key_template = self._templates.parse_key(key)
        tag_templates = self._templates.parse_tags(tags)

        def decorator[**P, R](function: Callable[P, Awaitable[R]], /) -> AsyncCachedFunction[P, R]:
            validate_async(function, "cache", self)
            parts = self._function_parts(
                qualified_name(function), policy, type_=return_type(function), encoding=encoding
            )
            return AsyncCachedFunction(
                function,
                self._templates.for_function(function, key_template, tag_templates),
                manual_results=parts.manual_results,
                calls=self._function_calls(policy, parts),
            )

        return decorator

    def batch(  # noqa: PLR0913, WPS211 - as of @cache(...)
        self,
        *,
        ttl: TTL | None = None,
        key: str | None = None,
        tags: Tags = (),
        stale: Stale | None = None,
        stampede: Stampede | None = None,
        load: Load | None = None,
        store: Store | None = None,
        codec: Codec | None = None,
        compressor: Compressor | None = None,
        cipher: Cipher | None = None,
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
            stale: as in ``@cache(...)``, per item: the due items of a call refresh in one load in the
                background; if_error and if_slow answer only when every missing item has a stale result.
            stampede: as in ``@cache(...)``, per item: lock_ttl locks each missing item that has no
                stale result, so another process loads it once; share_loads is unused.
            load: as in ``@cache(...)``; a batch is one load.
            store: as in ``@cache(...)``; slower_than is of the load of the whole batch.
            codec: as in ``@cache(...)``.
            compressor: as in ``@cache(...)``.
            cipher: as in ``@cache(...)``.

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
        policy = self._defaults.policy(
            ttl=ttl, stale=stale, stampede=stampede, load=load, store=store, not_found=NotFound()
        )
        avalidate_load_timeout(policy.load.timeout)
        encoding = self._encoding.override(codec=codec, compressor=compressor, cipher=cipher)

        key_template = self._templates.parse_key(key)
        tag_templates = self._templates.parse_tags(tags)

        def decorator[K: Hashable, R](function: AsyncBatchFunction[K, R], /) -> AsyncCachedBatchFunction[K, R]:
            validate_async(function, "cache", self)
            keys = self._templates.for_items(function, key_template, tag_templates)
            parts = self._function_parts(
                qualified_name(function), policy, type_=item_result_type(function), encoding=encoding
            )
            calls = AsyncBatchCalls[K, R](
                policy,
                call_results=parts.call_results,
                local_writes=self._local_writes,
                leases=self._leases,
                background_refresh=AsyncBackgroundRefresh(
                    leases=self._leases,
                    background=self._background,
                    refresh_timeout=policy.stale.refresh_timeout,
                    hooks=self._hooks,
                ),
                reporter=parts.reporter,
                hooks=self._hooks,
                clock=self._clock,
            )

            return AsyncCachedBatchFunction(function, keys, manual_results=parts.manual_results, calls=calls)

        return decorator

    def values[R](  # noqa: PLR0913, WPS211 - the groups of @cache(...), and the name and the type a function would give
        self,
        name: str,
        value_type: type[R],
        /,
        *,
        ttl: TTL | None = None,
        tags: Tags = (),
        stale: Stale | None = None,
        stampede: Stampede | None = None,
        load: Load | None = None,
        store: Store | None = None,
        not_found: NotFound | None = None,
        codec: Codec | None = None,
        compressor: Compressor | None = None,
        cipher: Cipher | None = None,
    ) -> AsyncValues[R]:
        """Keep values found by keys of yours, as ``users = cache.values("users", User, ttl=60)``.

        For data one place writes and another reads later, such as a session or a one-time code,
        and for code with no function to decorate: ``users.get_or_load(key, load)`` does what a
        call of a cached function does, with the same options. Make it once, as a decorator: calls
        of one AsyncValues share their loads, and calls of two do not.

        Args:
            name: what the key of each value starts with in the backend, as ``name:key``, and
                what the hooks name the values by. Give each AsyncValues of a cache a name of its
                own; a cached function whose key= starts with the same text shares their keys.
            value_type: what a value decodes as, such as ``User`` or ``dict[str, int]``.
            ttl: how long a value is fresh, as in ``@cache(...)``.
            tags: templates over ``{key}`` alone, such as ``["users", "user:{key}"]``; invalidate_tags
                of any of them makes the value a miss.
            stale: as in ``@cache(...)``.
            stampede: as in ``@cache(...)``.
            load: as in ``@cache(...)``.
            store: as in ``@cache(...)``.
            not_found: as in ``@cache(...)``.
            codec: as in ``@cache(...)``.
            compressor: as in ``@cache(...)``.
            cipher: as in ``@cache(...)``.

        Returns:
            The values.

        Raises:
            InvalidOptionsError: the options cannot work together, name is empty,
                has a colon or starts with ``"__"``, a tag names a field other than ``{key}``, or the codec cannot give value_type back.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> flags = cache.values("flags", dict[str, bool], ttl=30, tags=["flag:{key}"])
            >>> await flags.set("checkout", {"new_flow": True})
            >>> await flags.get("checkout")
            {'new_flow': True}
            >>> await cache.invalidate_tags("flag:checkout")
            >>> await flags.get("checkout") is None
            True
        """
        keys = self._templates.for_values(name, tags)
        policy = self._defaults.policy(
            ttl=ttl, stale=stale, stampede=stampede, load=load, store=store, not_found=not_found
        )
        avalidate_load_timeout(policy.load.timeout)
        encoding = self._encoding.override(codec=codec, compressor=compressor, cipher=cipher)

        parts = self._function_parts(name, policy, type_=value_type, encoding=encoding)
        calls = self._function_calls(policy, parts)
        return AsyncValues(name, keys, manual_results=parts.manual_results, calls=calls, policy=policy)

    def format(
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
            >>> cache = AsyncCache(AsyncMemoryBackend(), hmac_key="a secret of sixteen bytes or more")
            >>> cache.format("user:{email:hmac}", email="ada@example.com")
            'user:...'
            >>> key = cache.format("user:{email:hmac}", email="ada@example.com")
            >>> key == cache.format("user:{email:hmac}", email="ada@example.com")
            True
        """
        return self._templates.parse_template(template).format(args, kwargs)

    def invalidates(
        self,
        *,
        tags: Tags,
        mode: Invalidation = Invalidation.HARD,
    ) -> AsyncDecorator:
        """Invalidate tags after every call of a function that writes, as invalidate_tags would.

        The tags are filled from the arguments of each call, as those of ``@cache(...)``, and
        invalidated whether the call returns or raises: a write that raised may have changed data
        all the same, and a needless miss costs less than a stale result. An error of the backend
        goes to on_error, so the call returns or raises as it would without the decorator.

        Args:
            tags: templates like those of ``tags=``, such as ``["user:{user_id}"]``; a list or a tuple.
            mode: as in invalidate_tags.

        Returns:
            A decorator for a function of the side of the cache; it raises InvalidOptionsError
            for a template that names no parameter of the function.

        Raises:
            TypeError: tags is not a list or a tuple of str, or mode is no Invalidation.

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
        tag_templates = self._templates.parse_tags(tags)
        validate_type("mode", mode, Invalidation)

        def decorator[**P, R](function: Callable[P, Awaitable[R]], /) -> Callable[P, Awaitable[R]]:
            validate_async(function, "decorate", self)
            keys = self._templates.call_tags(function, tag_templates)

            @functools.wraps(function)
            async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                filled = keys.format(args, kwargs)
                try:
                    return await function(*args, **kwargs)
                finally:
                    # a write that raised may have changed data all the same
                    await self._invalidate_after_write(filled, mode)

            return wrapper

        return decorator

    async def invalidate_tags(self, *tags: str, mode: Invalidation = Invalidation.HARD) -> None:
        """Make every result stored with one of tags a miss, or stale for SOFT: no scan.

        Args:
            *tags: the tags, as the templates of ``tags=`` filled in.
            mode: HARD makes the results misses, in one call to the backend; SOFT makes them stale from
                now, so a function with Stale.while_revalidate answers with them while it refreshes
                them, in a compare-and-set a tag.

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
        validate_type("mode", mode, Invalidation)
        await self._local_writes.invalidate_tags(tags, mode)

    async def invalidate_all(self, *, mode: Invalidation = Invalidation.HARD) -> None:
        """Make every result and value of the cache a miss at once, or stale for SOFT: one version in the backend, no scan.

        The entries stay in the backend until their TTL ends; locks and rate limits are not entries
        and stay as they are.

        Args:
            mode: as in invalidate_tags.

        Raises:
            TypeError: mode is no Invalidation.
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
        validate_type("mode", mode, Invalidation)
        await self._local_writes.invalidate_tags((OwnTag.ALL,), mode)

    async def delete_all(self, *, starting_with: str = "") -> int:
        """Delete every entry of the cache from the backend now, to free its space; a scan of every key.

        invalidate_all makes the entries misses at once, and they take space until their TTL
        ends; this removes them. The keys of the cache's own, such as its locks and rate limits,
        stay. An entry stored meanwhile may stay or go. Over memcached it walks every key of the server.

        Args:
            starting_with: only the entries whose key starts with it, after the prefix of the
                cache, such as ``"report:"``; "" is every entry.

        Returns:
            How many keys were removed.

        Raises:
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
        if starting_with.startswith(OWN):
            msg = f"starting_with is {starting_with!r}: the keys of the cache's own start with {OWN!r}"
            raise InvalidOptionsError(msg)

        return await self._backend.delete_all(starting_with, but=OWN)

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

    async def open(self) -> None:
        """Open the backend and the fallback, such as the client of GLIDE or the subscription of a near cache.

        The first call opens them otherwise, as a client of httpx; call it to connect where the application starts,
        such as in the lifespan of an ASGI application: a with block does. Once closed, it raises ClosedError. What
        opened goes closed again should a part fail.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> await cache.open()
            >>> await cache.close()
        """
        async with contextlib.AsyncExitStack() as opened:
            for owned in self._owned():
                opened.push_async_callback(owned.backend.close)
                opened.push_async_callback(owned.close)
                await owned.open()  # noqa: WPS476 - each in turn, so a failure closes those before it
            opened.push_async_callback(self._lease_backend.close)
            await self._lease_backend.open()
            opened.pop_all()

    async def close(self) -> None:
        """Wait for the background refreshes, then refuse every call and close the backend and the fallback.

        The cache owns what it was given, as a backend owns its client. Each part is closed even
        when one before it fails or the call is cancelled; the error of the last one that failed is raised.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> await cache.close()
        """
        # run in reverse: the refreshes in the background end first, then the parts refuse calls and close
        async with contextlib.AsyncExitStack() as closing:
            for owned in self._owned():
                closing.push_async_callback(owned.backend.close)
                closing.push_async_callback(owned.close)
            closing.push_async_callback(self._lease_backend.close)
            closing.push_async_callback(self._background.close)

    async def __aenter__(self) -> Self:
        """Open the cache, and close it and its backend when the block ends, an error included.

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
        await self.open()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the cache."""
        await self.close()

    @override
    def __repr__(self) -> str:
        """Show the backend and the prefix of the cache."""
        backend, prefix = self._backend.backend, self._backend.prefix
        return f"{type(self).__name__}({backend!r}, prefix={prefix!r})"

    def _owned(self) -> list[AsyncKeyspaceBackend]:
        """The backends the cache was given, and closes: its own and the fallback; the locks share the first."""
        owned = [self._backend]
        if self._fallback is not None:
            owned.append(self._fallback.backend)
        return owned

    def _function_parts(
        self,
        name: str,
        policy: Policy,
        *,
        type_: object,
        encoding: Encoding,
    ) -> _FunctionParts:
        """``type_``: of a result, or of an item of a batch."""
        entry_codec: EntryCodec[Any] = EntryCodec(
            policy,
            PayloadCodec(type_, encoding),
            hooks=self._hooks,
            clock=self._clock,
        )
        reporter = CallReporter(name, policy.stale, hooks=self._hooks)

        call_results = AsyncCallResults(entry_codec, storage=self._storage, local_writes=self._local_writes)
        manual_results = AsyncManualResults(
            entry_codec,
            call_results=call_results,
            storage=self._storage,
            local_writes=self._local_writes,
            reporter=reporter,
        )
        return _FunctionParts(manual_results=manual_results, call_results=call_results, reporter=reporter)

    def _function_calls(self, policy: Policy, parts: _FunctionParts) -> AsyncFunctionCalls[Any]:
        return AsyncFunctionCalls(
            policy,
            call_results=parts.call_results,
            local_writes=self._local_writes,
            leases=self._leases,
            background_refresh=AsyncBackgroundRefresh(
                leases=self._leases,
                background=self._background,
                refresh_timeout=policy.stale.refresh_timeout,
                hooks=self._hooks,
            ),
            reporter=parts.reporter,
            hooks=self._hooks,
            clock=self._clock,
        )

    async def _invalidate_after_write(self, tags: tuple[str, ...], mode: Invalidation) -> None:
        """A failing backend goes to on_error: the write returns or raises as it would without it."""
        try:
            await self._local_writes.invalidate_tags(tags, mode)
        except BackendError as error:
            for tag in tags:
                self._hooks.on_error(ErrorEvent(Operation.INVALIDATE, tag, error))


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class _FunctionParts:
    # what one cached function, batch function or values is made of
    manual_results: AsyncManualResults[Any]
    call_results: AsyncCallResults[Any]
    reporter: CallReporter


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class _Defaults:
    # the options a cache gives every cached function and values that leave one out
    ttl: TTL | None
    stale: Stale
    stampede: Stampede
    load: Load
    store: Store
    not_found: NotFound

    def policy(
        self,
        *,
        ttl: TTL | None,
        stale: Stale | None,
        stampede: Stampede | None,
        load: Load | None,
        store: Store | None,
        not_found: NotFound | None,
    ) -> Policy:
        """The policy of a function, each option it leaves out the one of the cache; a ttl neither gives is refused."""
        if ttl is None:
            if self.ttl is None:
                msg = "ttl is given neither to the decorator nor to the cache: give one, such as ttl=60"
                raise InvalidOptionsError(msg)
            ttl = self.ttl

        return Policy.of(
            ttl=ttl,
            stale=self.stale if stale is None else stale,
            stampede=self.stampede if stampede is None else stampede,
            load=self.load if load is None else load,
            store=self.store if store is None else store,
            not_found=self.not_found if not_found is None else not_found,
        )
