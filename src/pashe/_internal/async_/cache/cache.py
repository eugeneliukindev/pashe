from __future__ import annotations

import contextlib
import functools
import time
import warnings
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Self, final, override

from pashe._internal.async_.backends.backend import AsyncBackend, AsyncScanningBackend
from pashe._internal.async_.backends.prefixed import AsyncPrefixedBackend
from pashe._internal.async_.cache.background_refresh import AsyncBackgroundRefresh
from pashe._internal.async_.cache.batch_calls import AsyncBatchCalls
from pashe._internal.async_.cache.cached import AsyncCachedFunction
from pashe._internal.async_.cache.cached_batch import AsyncCachedBatchFunction
from pashe._internal.async_.cache.cached_results import AsyncCachedResults
from pashe._internal.async_.cache.changes import AsyncChanges
from pashe._internal.async_.cache.function_calls import AsyncFunctionCalls
from pashe._internal.async_.cache.loads import AsyncBackgroundTasks
from pashe._internal.async_.cache.manual_results import AsyncManualResults
from pashe._internal.async_.cache.storage import AsyncStorage
from pashe._internal.async_.cache.values import AsyncValues
from pashe._internal.async_.locks.leases import AsyncLeases
from pashe._internal.async_.side import avalidate_load_timeout, validate_async
from pashe._internal.cache.answer import CallReporter
from pashe._internal.cache.encoding import DEFAULT_ENCODING
from pashe._internal.cache.entry_format import EntryFormat
from pashe._internal.cache.policy import Policy
from pashe._internal.cache.result_codec import ResultCodec
from pashe._internal.cache.value_types import batch_value_type, return_type
from pashe._internal.checks import FUNCTION, validate_item_types, validate_type
from pashe._internal.hooks import Hooks
from pashe._internal.keys.function import KeyFormat, qualified_name
from pashe._internal.layout import OWN, OwnTag
from pashe.errors import BackendError, InvalidOptionsError, OneProcessWarning
from pashe.hooks import Failure, Operation
from pashe.options import Fallback, Load, Negative, Stale, Stampede, Store

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Hashable
    from types import TracebackType

    from pashe._internal.async_.cache.batch_calls import AsyncBatchFunction
    from pashe._internal.async_.cache.cached import AsyncCachedFunctionDecorator
    from pashe._internal.async_.cache.cached_batch import AsyncCachedBatchFunctionDecorator
    from pashe._internal.async_.side import AsyncDecorator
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
        >>> await cache.aclose()
    """

    __slots__ = (
        "_backend",
        "_background",
        "_changes",
        "_clock",
        "_encoding",
        "_fallback",
        "_hooks",
        "_key_format",
        "_leases",
        "_storage",
    )

    def __init__(  # noqa: PLR0913, WPS211, WPS213 - a cache checks and wires every option it takes
        self,
        backend: AsyncBackend,
        /,
        *,
        prefix: str = "",
        codec: Codec | None = None,
        compressor: Compressor | None = None,
        cipher: Cipher | None = None,
        hooks: list[Hook] | tuple[Hook, ...] = (),
        fallback: Fallback[AsyncBackend] | None = None,
        key_secret: str | bytes | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Create a cache over backend; closing the cache closes it and the fallback.

        Args:
            backend: where entries live.
            prefix: put in front of every key, the cache's own included, so services can share a
                backend. The cache stores its own keys under ``prefix + "__"``: keys of yours must
                not start with ``"__"``.
            codec: the format of stored values; JSONCodec by default.
            compressor: shrinks stored values from its min_bytes; NoOpCompressor, which stores them as
                they are, by default.
            cipher: encrypts stored values, each for its key, after they are compressed; NoOpCipher,
                which stores them as they are, by default. Changing it makes every value a miss.
            hooks: what the cache tells about itself, for metrics and logs: each Hook gets how
                every call was answered, and the errors the cache works around.
            fallback: where cached functions store their results while the backend fails, and for
                how long: a Fallback over a backend of the side of the cache; none by default.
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
            ...     compressor=GzipCompressor(),
            ...     hooks=[PrintErrors()],
            ...     fallback=Fallback(AsyncMemoryBackend()),
            ... )
        """
        validate_type("backend", backend, AsyncBackend)
        validate_type("prefix", prefix, str)
        validate_type("fallback", fallback, Fallback | None)
        if fallback is not None:
            validate_type("Fallback.backend", fallback.backend, AsyncBackend)
            if fallback.backend is backend:
                msg = "Fallback.backend is the backend of the cache: it fails with it, so give it one of its own"
                raise InvalidOptionsError(msg)
        validate_type("clock", clock, FUNCTION)

        self._backend = AsyncPrefixedBackend(backend, prefix)
        self._encoding = DEFAULT_ENCODING.override(codec=codec, compressor=compressor, cipher=cipher)
        self._hooks = Hooks(hooks, key_prefix=prefix)
        self._fallback = (
            None if fallback is None else Fallback(AsyncPrefixedBackend(fallback.backend, prefix), ttl=fallback.ttl)
        )
        self._key_format = KeyFormat(key_secret, owner=type(self).__name__)
        self._clock = clock

        self._background = AsyncBackgroundTasks()
        self._storage = AsyncStorage(self._backend, fallback=self._fallback, hooks=self._hooks)
        self._changes = AsyncChanges(self._storage, clock=self._clock)
        self._leases = AsyncLeases(self._backend, hooks=self._hooks)

    def __call__(  # noqa: PLR0913, WPS211 - every option of a cached function, each by its name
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
        codec: Codec | None = None,
        compressor: Compressor | None = None,
        cipher: Cipher | None = None,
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
                share_loads, lock_for, refresh_early, jitter.
            load: how much a load may cost the source: how many run at once, and its timeout.
            store: which loaded results are stored; by default every one.
            negative: errors of the function that mean "there is no such data", kept as the answer for a
                while; by default Negative() stores none.
            codec: the format of its results, in place of the cache's; None takes the cache's, for each of the three.
            compressor: shrinks its results, in place of the cache's; NoOpCompressor() leaves them as they are.
            cipher: encrypts its results, in place of the cache's; NoOpCipher() leaves them readable.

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
        )
        avalidate_load_timeout(policy.load.timeout)
        encoding = self._encoding.override(codec=codec, compressor=compressor, cipher=cipher)
        if stampede.lock_for and not self._backend.shared_by_processes:
            msg = (
                "Stampede.lock_for locks a load across processes, but the backend lives in this process "
                "alone, where share_loads already shares it: drop lock_for, or use a shared backend"
            )
            warnings.warn(msg, OneProcessWarning, stacklevel=2)

        key_template = self._key_format.parse_key(key)
        tag_templates = self._key_format.parse_tags(tags)

        def decorator[**P, R](function: Callable[P, Awaitable[R]], /) -> AsyncCachedFunction[P, R]:
            validate_async(function, "cache", self)
            parts = self._parts(qualified_name(function), policy, ResultCodec(return_type(function), encoding))
            return AsyncCachedFunction(
                function,
                self._key_format.entry_keys(function, key_template, tag_templates),
                manual_results=parts.manual_results,
                calls=self._function_calls(policy, parts),
            )

        return decorator

    def batch(  # noqa: PLR0913, WPS211 - as of @cache(...)
        self,
        *,
        ttl: TTL,
        key: str | None = None,
        tags: Tags = (),
        stale: Stale = Stale(),
        stampede: Stampede = Stampede(),
        load: Load = Load(),
        store: Store = Store(),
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
            stale: its if_error: when the batch function raises, the stale results of its items
                answer, if each item has one, and the error goes to on_error. A batch waits for its
                load and refreshes nothing in the background: while_revalidate and if_slow are refused.
            stampede: its jitter. A batch shares no loads and refreshes nothing in the background:
                lock_for and refresh_early are refused, share_loads unused.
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
        policy = Policy.of_batch(
            ttl=ttl,
            stale=stale,
            stampede=stampede,
            load=load,
            store=store,
        )
        avalidate_load_timeout(policy.load.timeout)
        encoding = self._encoding.override(codec=codec, compressor=compressor, cipher=cipher)

        key_template = self._key_format.parse_key(key)
        tag_templates = self._key_format.parse_tags(tags)

        def decorator[K: Hashable, R](function: AsyncBatchFunction[K, R], /) -> AsyncCachedBatchFunction[K, R]:
            validate_async(function, "cache", self)
            keys = self._key_format.item_keys(function, key_template, tag_templates)
            parts = self._parts(qualified_name(function), policy, ResultCodec(batch_value_type(function), encoding))
            calls = AsyncBatchCalls[K, R](
                policy,
                cached_results=parts.cached_results,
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
        ttl: TTL,
        tags: Tags = (),
        stale: Stale = Stale(),
        stampede: Stampede = Stampede(),
        load: Load = Load(),
        store: Store = Store(),
        negative: Negative = Negative(),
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
            negative: as in ``@cache(...)``.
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
        validate_type("name", name, str)
        keys = self._key_format.value_keys(name, tags)
        policy = Policy.of(
            ttl=ttl,
            stale=stale,
            stampede=stampede,
            load=load,
            store=store,
            negative=negative,
        )
        avalidate_load_timeout(policy.load.timeout)
        encoding = self._encoding.override(codec=codec, compressor=compressor, cipher=cipher)
        parts = self._parts(name, policy, ResultCodec(value_type, encoding))
        calls = self._function_calls(policy, parts)
        return AsyncValues(name, keys, manual_results=parts.manual_results, calls=calls, policy=policy)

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
    ) -> AsyncDecorator:
        """Invalidate tags after every call of a function that writes, as invalidate_tags would.

        The tags are filled from the arguments of each call, as those of ``@cache(...)``, and
        invalidated whether the call returns or raises: a write that raised may have changed data
        all the same, and a needless miss costs less than a stale result. An error of the backend
        goes to on_error, so the call returns or raises as it would without the decorator.

        Args:
            tags: templates like those of ``tags=``, such as ``["user:{user_id}"]``; a list or a tuple.

        Returns:
            A decorator for a function of the side of the cache; it raises InvalidOptionsError
            for a template that names no parameter of the function.

        Raises:
            TypeError: tags is not a list or a tuple of str.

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

        def decorator[**P, R](function: Callable[P, Awaitable[R]], /) -> Callable[P, Awaitable[R]]:
            validate_async(function, "decorate", self)
            keys = self._key_format.call_tags(function, tag_templates)

            @functools.wraps(function)
            async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                filled = keys.tags(args, kwargs)
                try:
                    return await function(*args, **kwargs)
                finally:
                    # a write that raised may have changed data all the same
                    await self._invalidate_after_write(filled)

            return wrapper

        return decorator

    async def invalidate_tags(self, *tags: str) -> None:
        """Make every result stored with one of tags a miss: one call to the backend, no scan.

        Args:
            *tags: the tags, as the templates of ``tags=`` filled in.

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
        await self._storage.invalidate_tags(tags)

    async def invalidate_all(self) -> None:
        """Make every result and value of the cache a miss at once: one version in the backend, no scan.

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
        """Start what the backend and the fallback run in the background, such as the subscription of a near cache.

        Call it where the application starts, after a fork, in the loop that serves it: a with block does. It may be
        left out: the backend starts it on its first call then, and its first reads go without it.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> await cache.open()
            >>> await cache.aclose()
        """
        await self._backend.open()
        if self._fallback is not None:
            await self._fallback.backend.open()

    async def aclose(self) -> None:
        """Wait for the background refreshes, then close the backend and the fallback.

        The cache owns what it was given, as a backend owns its client. Each part is closed even
        when one before it fails or the call is cancelled; the error of the last one that failed is raised.

        Examples:
            >>> from pashe import AsyncCache
            >>> from pashe.backends import AsyncMemoryBackend
            >>> cache = AsyncCache(AsyncMemoryBackend())
            >>> await cache.aclose()
        """
        # run in reverse: background, backend, fallback
        async with contextlib.AsyncExitStack() as closing:
            if self._fallback is not None:
                closing.push_async_callback(self._fallback.backend.aclose)
            closing.push_async_callback(self._backend.aclose)
            closing.push_async_callback(self._background.aclose)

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
        await self.aclose()

    @override
    def __repr__(self) -> str:
        """Show the backend and the prefix of the cache."""
        backend, prefix = self._backend.backend, self._backend.prefix
        return f"{type(self).__name__}({backend!r}, prefix={prefix!r})"

    def _parts(
        self,
        name: str,
        policy: Policy,
        result_codec: ResultCodec[Any],
    ) -> _Parts:
        """``result_codec``: of a result, or of an item of a batch."""
        entry_format = EntryFormat(
            policy, result_codec, hooks=self._hooks, key_prefix=self._backend.prefix, clock=self._clock
        )
        reporter = CallReporter(name, policy.stale, hooks=self._hooks, key_prefix=self._backend.prefix)

        cached_results = AsyncCachedResults(entry_format, storage=self._storage, changes=self._changes)
        manual_results = AsyncManualResults(
            entry_format,
            cached_results=cached_results,
            storage=self._storage,
            changes=self._changes,
            reporter=reporter,
        )
        return _Parts(manual_results=manual_results, cached_results=cached_results, reporter=reporter)

    def _function_calls(self, policy: Policy, parts: _Parts) -> AsyncFunctionCalls[Any]:
        return AsyncFunctionCalls(
            policy,
            cached_results=parts.cached_results,
            leases=self._leases,
            background_refresh=AsyncBackgroundRefresh(
                leases=self._leases,
                background=self._background,
                refresh_for=policy.stale.refresh_for,
                hooks=self._hooks,
            ),
            reporter=parts.reporter,
            hooks=self._hooks,
            key_prefix=self._backend.prefix,
            clock=self._clock,
        )

    async def _invalidate_after_write(self, tags: tuple[str, ...]) -> None:
        """A failing backend goes to on_error: the write returns or raises as it would without it."""
        try:
            await self._storage.invalidate_tags(tags)
        except BackendError as error:
            for tag in tags:
                self._hooks.on_error(Failure(Operation.INVALIDATE, tag, error))


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class _Parts:
    # what one cached function, batch function or values is made of
    manual_results: AsyncManualResults[Any]
    cached_results: AsyncCachedResults[Any]
    reporter: CallReporter
