"""Errors pashe raises, and the warnings it gives."""

__all__ = [
    "BackendError",
    "CipherError",
    "CircuitOpenError",
    "ClosedError",
    "CodecError",
    "CompressorError",
    "EntryError",
    "EntryTooLargeError",
    "EntryTypeError",
    "InvalidOptionsError",
    "LoadLimitError",
    "LoadTimeoutError",
    "LockLoss",
    "LockLostError",
    "LockTimeoutError",
    "MissingExtraError",
    "NotFoundError",
    "OneProcessWarning",
    "PasheError",
    "PurgeError",
    "RateLimitedError",
]

import enum
from typing import override


class PasheError(Exception):
    """The base of every error pashe raises.

    Examples:
        One except catches a refused option and a refused operation alike:

        >>> from pashe.backends import MemoryBackend
        >>> from pashe.errors import PasheError
        >>> from pashe.options import Stale
        >>> backend = MemoryBackend()
        >>> backend.set("visits", b"ada")
        >>> for attempt in (lambda: Stale(while_revalidate=-1), lambda: backend.incr("visits", 1)):
        ...     try:
        ...         attempt()
        ...     except PasheError as error:
        ...         print(type(error).__name__)
        InvalidOptionsError
        EntryTypeError
    """


class InvalidOptionsError(PasheError, ValueError):
    """Options that cannot work, such as a negative limit.

    Examples:
        It is raised where the options are made, before any call, and is a ValueError too:

        >>> from pashe.options import IfError
        >>> IfError(0)
        Traceback (most recent call last):
            ...
        pashe.errors.InvalidOptionsError: IfError.stale_for is 0: a window, more than 0 seconds
    """


class ClosedError(PasheError):
    """A call of a cache, locks or a rate limiter after its close: a closed one opens no more, as a client of httpx.

    One opens on its first call, or before it with ``async with``, ``with`` or ``open()``, and serves
    until ``close()``.

    Attributes:
        owner: what is closed, such as ``"Cache"``.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> with Cache(MemoryBackend()) as cache:
        ...     cache.ping()
        >>> cache.ping()
        Traceback (most recent call last):
            ...
        pashe.errors.ClosedError: Cache is closed: a closed one opens no more, make a new one
    """

    owner: str

    def __init__(self, owner: str) -> None:
        """Create the error.

        Args:
            owner: what is closed, such as ``"Cache"``.
        """
        # the argument, not the message: pickle calls it again with it
        super().__init__(owner)

        self.owner = owner

    @override
    def __str__(self) -> str:
        return f"{self.owner} is closed: a closed one opens no more, make a new one"


class MissingExtraError(PasheError, ModuleNotFoundError):
    """A module of pashe.contrib imported without its extra; the message says how to install it.

    Attributes:
        module: the module of pashe that needs the extra.
        extra: the extra of pashe the module needs.

    Examples:
        >>> from pashe.errors import MissingExtraError
        >>> print(MissingExtraError("pashe.contrib.orjson", "orjson", name="meteorjson"))
        pashe.contrib.orjson needs the orjson extra: pip install "pashe[orjson]" or uv add "pashe[orjson]"
    """

    module: str
    extra: str

    def __init__(
        self,
        module: str,
        extra: str,
        *,
        name: str | None = None,
    ) -> None:
        """Create the error.

        Args:
            module: the module of pashe that needs the extra.
            extra: the extra of pashe the module needs.
            name: the dependency that failed to import, as ModuleNotFoundError has it.
        """
        # the arguments, not the message: pickle calls it again with them
        super().__init__(module, extra, name=name)

        self.module = module
        self.extra = extra

    @override
    def __str__(self) -> str:
        return f'{self.module} needs the {self.extra} extra: pip install "pashe[{self.extra}]" or uv add "pashe[{self.extra}]"'


class BackendError(PasheError):
    """The backend, or the bus of a near cache, failed or cannot be reached; the error of its client is the ``__cause__``.

    A backend raises it for every failure the caller cannot fix by changing the call.

    Examples:
        Catching it covers CircuitOpenError too, raised once the breaker skips the backend:

        >>> from pashe.breakers import CircuitBreaker
        >>> from pashe.errors import BackendError
        >>> breaker = CircuitBreaker(max_failures=1)
        >>> for _ in range(2):
        ...     try:
        ...         with breaker.guarding():
        ...             raise BackendError("redis is down") from ConnectionError("connection refused")
        ...     except BackendError as error:
        ...         print(type(error).__name__, repr(error.__cause__))
        BackendError ConnectionError('connection refused')
        CircuitOpenError None
    """


class CircuitOpenError(BackendError):
    """The Breaker of the backend is open after the backend failed: the call skipped it, without a wait.

    Attributes:
        failures: the failures in a row that opened it.

    Examples:
        >>> from pashe.breakers import CircuitBreaker
        >>> from pashe.errors import BackendError, CircuitOpenError
        >>> breaker = CircuitBreaker(max_failures=3)
        >>> for _ in range(3):
        ...     try:
        ...         with breaker.guarding():
        ...             raise BackendError("connection refused")
        ...     except BackendError:
        ...         pass
        >>> try:
        ...     with breaker.guarding():
        ...         pass
        ... except CircuitOpenError as error:
        ...     print(error.failures)
        3
    """

    failures: int

    def __init__(self, failures: int) -> None:
        """Create the error.

        Args:
            failures: the failures in a row that opened it.
        """
        # the arguments, not the message: pickle calls it again with them
        super().__init__(failures)

        self.failures = failures

    @override
    def __str__(self) -> str:
        return f"the backend is skipped: it failed {self.failures} times in a row"


class EntryError(PasheError):
    """What the backend stores under a key of the cache is not what the cache stores there.

    An entry cut short or of another format is a miss, and goes to on_error. What is no version under
    the key of a tag is raised: no call can tell which entries of the tag are live.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.errors import EntryError
        >>> backend = MemoryBackend()
        >>> @Cache(backend)(ttl=60, key="user:{user_id}", tags=["users"])
        ... def get_user(user_id: int) -> dict[str, int]:
        ...     return {"id": user_id}
        >>> backend.set("__tag:users", b"4 2")  # written by someone else
        >>> try:
        ...     get_user(1)
        ... except EntryError as error:
        ...     print(error)
        what is stored under the key of a tag is not letters and digits
    """


class EntryTypeError(PasheError, TypeError):
    """An entry holds data the operation cannot use, such as ``incr`` on a value that is not an integer.

    Examples:
        >>> from pashe.backends import MemoryBackend
        >>> backend = MemoryBackend()
        >>> backend.set("visits", b"ada")
        >>> backend.incr("visits", 1)
        Traceback (most recent call last):
            ...
        pashe.errors.EntryTypeError: memory: value is not an integer
    """


class EntryTooLargeError(PasheError):
    """A value the backend does not store, as it does not fit even alone, such as over ``max_bytes`` of memory.

    A cache reports it to on_error and answers without storing; the backend is up, so it is no BackendError.

    Attributes:
        size_bytes: the bytes the key and the value take together; None when the backend does not tell.
        max_bytes: the most bytes the backend stores; None when the backend does not tell.

    Examples:
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.errors import EntryTooLargeError
        >>> backend = MemoryBackend(max_bytes=64)
        >>> try:
        ...     backend.set("report:7", b"x" * 100)
        ... except EntryTooLargeError as error:
        ...     print(error.size_bytes, error.max_bytes)
        108 64
    """

    size_bytes: int | None
    max_bytes: int | None

    def __init__(self, size_bytes: int | None, max_bytes: int | None) -> None:
        """Create the error.

        Args:
            size_bytes: the bytes the key and the value take together; None when the backend does not tell.
            max_bytes: the most bytes the backend stores; None when the backend does not tell.
        """
        # the arguments, not the message: pickle calls it again with them
        super().__init__(size_bytes, max_bytes)

        self.size_bytes = size_bytes
        self.max_bytes = max_bytes

    @override
    def __str__(self) -> str:
        if self.size_bytes is None or self.max_bytes is None:
            return "the value does not fit into the backend"
        return f"{self.size_bytes} bytes do not fit into max_bytes {self.max_bytes}"


class CodecError(PasheError):
    """A value could not be turned into bytes, or bytes into a value of the asked type.

    Examples:
        >>> from pashe.codecs import JSONCodec
        >>> from pashe.errors import CodecError
        >>> try:
        ...     JSONCodec().encode({"opened": object()})
        ... except CodecError as error:
        ...     print(error.__cause__)
        Object of type object is not JSON serializable
    """


class CompressorError(PasheError):
    """Bytes could not be compressed, or what was stored is not what the compressor made.

    Examples:
        >>> from pashe.compressors import GzipCompressor
        >>> from pashe.errors import CompressorError
        >>> try:
        ...     GzipCompressor().decompress(b"pashe")
        ... except CompressorError as error:
        ...     print(error)
        not gzip data
    """


class CipherError(PasheError):
    """Bytes could not be encrypted, or what was stored is not what the cipher made for this key with its secrets.

    Examples:
        >>> from pashe.contrib.cryptography import AESCipher
        >>> from pashe.errors import CipherError
        >>> cipher = AESCipher(secret="a secret of sixteen bytes or more")
        >>> try:
        ...     cipher.decrypt(b"pashe", b"user:1")
        ... except CipherError as error:
        ...     print(error)
        encrypted with another secret, changed, or moved from another key
    """


class NotFoundError(PasheError, LookupError):
    """A cached function raised, or NotFound stored, the answer "there is no such data".

    When the function raised it, the exception of the function is the ``__cause__``. The basic API does
    not raise it: ``get`` returns None on a miss.

    Attributes:
        key: the key of the call, with the prefix of the cache, as the backend stores it.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.errors import NotFoundError
        >>> from pashe.options import NotFound
        >>> class UserNotFoundError(LookupError):
        ...     pass
        >>> cache = Cache(MemoryBackend(), prefix="app:")
        >>> @cache(ttl=60, key="user:{user_id}", not_found=NotFound(30, on=UserNotFoundError))
        ... def get_user(user_id: int) -> dict[str, int]:
        ...     raise UserNotFoundError(user_id)
        >>> try:
        ...     get_user(7)
        ... except NotFoundError as error:
        ...     print(error.key, repr(error.__cause__))
        app:user:7 UserNotFoundError(7)
    """

    key: str

    def __init__(self, key: str) -> None:
        """Create the error.

        Args:
            key: the key of the call, with the prefix of the cache, as the backend stores it.
        """
        # the arguments, not the message: pickle calls it again with them
        super().__init__(key)

        self.key = key

    @override
    def __str__(self) -> str:
        return f"{self.key!r} was not found"


class LoadTimeoutError(PasheError, TimeoutError):
    """A load of a cached function ran past its Load.timeout, and was cancelled.

    Attributes:
        key: the key of the call, with the prefix of the cache, as the backend stores it; "" for a batch.
        timeout_seconds: the seconds the call could wait for its load.

    Examples:
        >>> import asyncio
        >>> from pashe import AsyncCache
        >>> from pashe.backends import AsyncMemoryBackend
        >>> from pashe.errors import LoadTimeoutError
        >>> from pashe.options import Load
        >>> cache = AsyncCache(AsyncMemoryBackend())
        >>> @cache(ttl=60, key="report:{report_id}", load=Load(timeout=0.01))
        ... async def build_report(report_id: int) -> str:
        ...     await asyncio.sleep(1)
        ...     return "done"
        >>> try:
        ...     asyncio.run(build_report(7))
        ... except LoadTimeoutError as error:
        ...     print(error.key, error.timeout_seconds)
        report:7 0.01
    """

    key: str
    timeout_seconds: float

    def __init__(self, key: str, timeout_seconds: float) -> None:
        """Create the error.

        Args:
            key: the key of the call.
            timeout_seconds: the seconds the call could wait for its load.
        """
        super().__init__(key, timeout_seconds)

        self.key = key
        self.timeout_seconds = timeout_seconds

    @override
    def __str__(self) -> str:
        return f"the load of {self.key!r} ran past its timeout of {self.timeout_seconds}s"


class LoadLimitError(PasheError):
    """A load refused by ``Load.max_at_once``: every slot was taken and an old result can answer.

    Examples:
        The call is not refused: the stale result answers it, and the hooks hear the error:

        >>> import asyncio
        >>> from pashe import AsyncCache
        >>> from pashe.backends import AsyncMemoryBackend
        >>> from pashe.hooks import ErrorEvent, Hook
        >>> from pashe.options import IfError, Load, Stale
        >>> class PrintErrors(Hook):
        ...     def on_error(self, event: ErrorEvent, /) -> None:
        ...         print(type(event.error).__name__)
        >>> now = 0.0
        >>> cache = AsyncCache(AsyncMemoryBackend(clock=lambda: now), hooks=[PrintErrors()], clock=lambda: now)
        >>> stale = Stale(if_error=600)
        >>> @cache(ttl=60, key="rate:{currency}", stale=stale, load=Load(max_at_once=1))
        ... async def get_rate(currency: str) -> float:
        ...     await asyncio.sleep(0.01)
        ...     return {"EUR": 1.08, "USD": 1.0}[currency]
        >>> async def stale_rates() -> list[float]:
        ...     await get_rate("EUR")
        ...     await get_rate("USD")
        ...     global now
        ...     now = 120.0
        ...     return await asyncio.gather(get_rate("EUR"), get_rate("USD"))
        >>> asyncio.run(stale_rates())
        LoadLimitError
        [1.08, 1.0]
    """

    @override
    def __str__(self) -> str:
        return "every load slot is taken"


class LockTimeoutError(PasheError, TimeoutError):
    """A lock stayed busy for the whole timeout of the wait.

    Attributes:
        key: the name of the lock.
        timeout_seconds: the seconds the wait took; only a wait with a timeout ends with this error.

    Examples:
        >>> from pashe import Locks
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.errors import LockTimeoutError
        >>> locks = Locks(MemoryBackend())
        >>> held = locks.try_lock("report", ttl=30)
        >>> try:
        ...     with locks.lock("report", ttl=30, timeout=0.01):
        ...         pass
        ... except LockTimeoutError as error:
        ...     print(error.key, error.timeout_seconds)
        report 0.01
    """

    key: str
    timeout_seconds: float | None

    def __init__(self, key: str, timeout_seconds: float | None) -> None:
        """Create the error.

        Args:
            key: the name of the lock.
            timeout_seconds: the seconds the wait took.
        """
        # the arguments, not the message: pickle calls it again with them
        super().__init__(key, timeout_seconds)

        self.key = key
        self.timeout_seconds = timeout_seconds

    @override
    def __str__(self) -> str:
        return f"the lock {self.key!r} stayed busy for {self.timeout_seconds}s"


class RateLimitedError(PasheError):
    """A call over its rate limit.

    Attributes:
        retry_after_seconds: seconds until a call would pass again if no other calls come, for a
            ``Retry-After`` header.

    Examples:
        >>> from pashe import RateLimiter
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.errors import RateLimitedError
        >>> from pashe.limits import FixedWindow
        >>> limiter = RateLimiter(MemoryBackend())
        >>> @limiter.limited(FixedWindow(calls=1, per=60), key="login:{email}")
        ... def send_login_code(email: str) -> str:
        ...     return "sent"
        >>> send_login_code("ada@example.com")
        'sent'
        >>> try:
        ...     send_login_code("ada@example.com")
        ... except RateLimitedError as error:
        ...     print(error.retry_after_seconds)
        60.0
    """

    retry_after_seconds: float

    def __init__(self, retry_after_seconds: float) -> None:
        """Create the error.

        Args:
            retry_after_seconds: seconds until a call would pass again if no other calls come, for a
                ``Retry-After`` header.
        """
        # the arguments, not the message: pickle calls it again with them
        super().__init__(retry_after_seconds)

        self.retry_after_seconds = retry_after_seconds

    @override
    def __str__(self) -> str:
        return f"rate limited, retry after {self.retry_after_seconds:.3f}s"


class PurgeError(PasheError):
    """A CDN did not purge: it refused, or no answer came; its copies stay until their TTL ends.

    Attributes:
        reason: why, such as ``"the CDN answered 403"``.
        status: the status of its answer, such as 429 when there were too many requests; None when
            none came.

    Examples:
        >>> from pashe.errors import PurgeError
        >>> print(PurgeError("the CDN answered 429", 429))
        not purged: the CDN answered 429
    """

    reason: str
    status: int | None

    def __init__(self, reason: str, status: int | None = None) -> None:
        """Create the error.

        Args:
            reason: why it did not purge.
            status: the status of its answer, None when none came.
        """
        # the arguments, not the message: pickle calls it again with them
        super().__init__(reason, status)

        self.reason = reason
        self.status = status

    @override
    def __str__(self) -> str:
        return f"not purged: {self.reason}"


class OneProcessWarning(UserWarning):
    """An option that shares across processes, over a backend that lives in one process.

    It works, but only within this process, which a service of many processes doesn't expect:
    ``Stampede.lock_ttl``, whose load ``share_loads`` already shares here, a near cache whose copies
    add nothing, and locks and rate limits, which hold off and count the callers of this process
    alone. A service of one process, and tests that swap the shared backend for memory, can
    silence it alone: ``filterwarnings = ["ignore::pashe.errors.OneProcessWarning"]``.

    Examples:
        >>> import warnings
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.options import Stampede
        >>> cache = Cache(MemoryBackend())
        >>> with warnings.catch_warnings(record=True) as caught:
        ...     warnings.simplefilter("always")
        ...     decorator = cache(ttl=60, stampede=Stampede(lock_ttl=30))
        >>> [warning.category.__name__ for warning in caught]
        ['OneProcessWarning']
    """


class LockLoss(enum.StrEnum):
    """Why a held lock was lost."""

    EXPIRED = "expired"
    NOT_EXTENDED = "not_extended"


class LockLostError(PasheError):
    """A lock expired before its holder extended it; someone else may hold it now.

    Attributes:
        key: the name of the lock.
        reason: why it was lost.

    Examples:
        >>> from pashe.errors import LockLoss, LockLostError
        >>> error = LockLostError("report", LockLoss.EXPIRED)
        >>> error.key, error.reason
        ('report', <LockLoss.EXPIRED: 'expired'>)
    """

    key: str
    reason: LockLoss

    def __init__(self, key: str, reason: LockLoss) -> None:
        """Create the error.

        Args:
            key: the name of the lock.
            reason: why it was lost.
        """
        # the arguments, not the message: pickle calls it again with them
        super().__init__(key, reason)

        self.key = key
        self.reason = reason

    @override
    def __str__(self) -> str:
        if self.reason is LockLoss.EXPIRED:
            return f"the lock {self.key!r} expired"
        return f"the lock {self.key!r} could not be extended"
