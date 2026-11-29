"""Errors pashe raises, and the warnings it gives."""

import enum
from typing import override

__all__ = [
    "BackendError",
    "CircuitOpenError",
    "CodecError",
    "InvalidOptionsError",
    "LockLoss",
    "LockLostError",
    "LockTimeoutError",
    "MissingExtraError",
    "NotFoundError",
    "OneProcessWarning",
    "OverloadedError",
    "PasheError",
    "RateLimitedError",
    "ValueTooLargeError",
    "WrongTypeError",
]


class PasheError(Exception):
    """The base of every error pashe raises."""


class InvalidOptionsError(PasheError, ValueError):
    """Options that cannot work, such as a negative limit."""


class BackendError(PasheError):
    """The backend failed or cannot be reached; the error of its client is the ``__cause__``.

    A backend raises it for every failure the caller cannot fix by changing the call.
    """


class CircuitOpenError(BackendError):
    """The Breaker of the backend is open after the backend failed: the call skipped it, without a wait.

    Attributes:
        failures: the failures in a row that opened it.

    Examples:
        >>> from pashe.errors import CircuitOpenError
        >>> print(CircuitOpenError(5))
        the backend is skipped: it failed 5 times in a row
    """

    failures: int

    def __init__(self, failures: int) -> None:
        """Create the error.

        Args:
            failures: the failures in a row that opened it.
        """
        super().__init__(failures)  # the arguments, not the message: pickle calls it again with them

        self.failures = failures

    @override
    def __str__(self) -> str:
        return f"the backend is skipped: it failed {self.failures} times in a row"


class NotFoundError(PasheError, LookupError):
    """A cached function raised, or negative caching kept, the answer "there is no such data".

    When the function raised it, the exception of the function is the ``__cause__``. The basic API does
    not raise it: ``get`` returns None on a miss.

    Attributes:
        key: the key of the call, with the prefix of the cache, as the backend keeps it.

    Examples:
        >>> from pashe.errors import NotFoundError
        >>> print(NotFoundError("user:1"))
        'user:1' was not found
    """

    key: str

    def __init__(self, key: str) -> None:
        """Create the error.

        Args:
            key: the key of the call, with the prefix of the cache, as the backend keeps it.
        """
        super().__init__(key)  # the arguments, not the message: pickle calls it again with them

        self.key = key

    @override
    def __str__(self) -> str:
        return f"{self.key!r} was not found"


class CodecError(PasheError):
    """A value could not be turned into bytes, or bytes into a value of the asked type."""


class WrongTypeError(PasheError, TypeError):
    """An entry holds data the operation cannot use, such as ``incr`` on a value that is not an integer."""


class ValueTooLargeError(PasheError):
    """A value the backend does not store, as it does not fit even alone, such as over ``max_bytes`` of memory.

    A cache reports it to on_error and answers without storing; the backend is up, so it is no BackendError.

    Attributes:
        size_bytes: the bytes the key and the value take together; None when the backend does not tell.
        max_bytes: the most bytes the backend keeps; None when the backend does not tell.

    Examples:
        >>> from pashe.errors import ValueTooLargeError
        >>> print(ValueTooLargeError(2048, 1024))
        2048 bytes do not fit into max_bytes 1024
        >>> print(ValueTooLargeError(None, None))
        the value does not fit into the backend
    """

    size_bytes: int | None
    max_bytes: int | None

    def __init__(self, size_bytes: int | None, max_bytes: int | None) -> None:
        """Create the error.

        Args:
            size_bytes: the bytes the key and the value take together; None when the backend does not tell.
            max_bytes: the most bytes the backend keeps; None when the backend does not tell.
        """
        super().__init__(size_bytes, max_bytes)  # the arguments, not the message: pickle calls it again with them

        self.size_bytes = size_bytes
        self.max_bytes = max_bytes

    @override
    def __str__(self) -> str:
        if self.size_bytes is None or self.max_bytes is None:
            return "the value does not fit into the backend"
        return f"{self.size_bytes} bytes do not fit into max_bytes {self.max_bytes}"


class LockTimeoutError(PasheError, TimeoutError):
    """A lock stayed busy for the whole timeout of the wait.

    Attributes:
        key: the name of the lock.
        timeout_seconds: the seconds the wait took; only a wait with a timeout ends with this error.

    Examples:
        >>> from pashe.errors import LockTimeoutError
        >>> print(LockTimeoutError("report", 5.0))
        the lock 'report' stayed busy for 5.0s
    """

    key: str
    timeout_seconds: float | None

    def __init__(self, key: str, timeout_seconds: float | None) -> None:
        """Create the error.

        Args:
            key: the name of the lock.
            timeout_seconds: the seconds the wait took.
        """
        super().__init__(key, timeout_seconds)  # the arguments, not the message: pickle calls it again with them

        self.key = key
        self.timeout_seconds = timeout_seconds

    @override
    def __str__(self) -> str:
        return f"the lock {self.key!r} stayed busy for {self.timeout_seconds}s"


class LoadTimeoutError(PasheError, TimeoutError):
    """A load of a cached function ran past its Load.timeout, and was cancelled.

    Attributes:
        key: the key of the call, with the prefix of the cache, as the backend keeps it; "" for a batch.
        timeout_seconds: the seconds the call could wait for its load.

    Examples:
        >>> from pashe.errors import LoadTimeoutError
        >>> print(LoadTimeoutError("user:1", 2.0))
        the load of 'user:1' ran past its timeout of 2.0s
    """

    key: str
    timeout_seconds: float

    def __init__(self, key: str, timeout_seconds: float) -> None:
        """Create the error.

        Args:
            key: the key of the call.
            timeout_seconds: the seconds the call could wait for its load.
        """
        super().__init__(key, timeout_seconds)  # the arguments, as in LockTimeoutError

        self.key = key
        self.timeout_seconds = timeout_seconds

    @override
    def __str__(self) -> str:
        return f"the load of {self.key!r} ran past its timeout of {self.timeout_seconds}s"


class LockLoss(enum.StrEnum):
    """Why a held lock was lost."""

    EXPIRED = "expired"  # the backend no longer had it
    NOT_EXTENDED = "not_extended"  # the backend failed to extend it; its error is the __cause__


class LockLostError(PasheError):
    """A lock expired before its holder extended it; someone else may hold it now.

    Attributes:
        key: the name of the lock.
        reason: why it was lost.

    Examples:
        >>> from pashe.errors import LockLoss, LockLostError
        >>> print(LockLostError("report", LockLoss.EXPIRED))
        the lock 'report' expired
    """

    key: str
    reason: LockLoss

    def __init__(self, key: str, reason: LockLoss) -> None:
        """Create the error.

        Args:
            key: the name of the lock.
            reason: why it was lost.
        """
        super().__init__(key, reason)  # the arguments, not the message: pickle calls it again with them

        self.key = key
        self.reason = reason

    @override
    def __str__(self) -> str:
        if self.reason is LockLoss.EXPIRED:
            return f"the lock {self.key!r} expired"
        return f"the lock {self.key!r} could not be extended"


class RateLimitedError(PasheError):
    """A call over its rate limit.

    Attributes:
        retry_after_seconds: seconds until a call would pass again if no other calls come, for a
            ``Retry-After`` header.

    Examples:
        >>> from pashe.errors import RateLimitedError
        >>> RateLimitedError(1.5).retry_after_seconds
        1.5
    """

    retry_after_seconds: float

    def __init__(self, retry_after_seconds: float) -> None:
        """Create the error.

        Args:
            retry_after_seconds: seconds until a call would pass again if no other calls come, for a
                ``Retry-After`` header.
        """
        super().__init__(retry_after_seconds)  # the arguments, not the message: pickle calls it again with them

        self.retry_after_seconds = retry_after_seconds

    @override
    def __str__(self) -> str:
        return f"rate limited, retry after {self.retry_after_seconds:.3f}s"


class OverloadedError(PasheError):
    """A load refused by ``Load.max_at_once``: every slot was taken and an old result can answer."""

    @override
    def __str__(self) -> str:
        return "every load slot is taken"


class MissingExtraError(PasheError, ModuleNotFoundError):
    """A module of pashe.contrib imported without its extra; the message says how to install it.

    Attributes:
        module: the module of pashe that needs the extra.
        extra: the extra of pashe the module needs.

    Examples:
        >>> from pashe.errors import MissingExtraError
        >>> print(MissingExtraError("pashe.contrib.orjson", "orjson", name="orjson"))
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
        super().__init__(module, extra, name=name)  # the arguments, not the message: pickle calls it again with them

        self.module = module
        self.extra = extra

    @override
    def __str__(self) -> str:
        return f'{self.module} needs the {self.extra} extra: pip install "pashe[{self.extra}]" or uv add "pashe[{self.extra}]"'


class OneProcessWarning(UserWarning):
    """An option that shares across processes, over a backend that lives in one process.

    It works, but only within this process, which a service of many processes doesn't expect:
    ``Stampede.lock_for``, whose load ``share_loads`` already shares here, a near cache whose copies
    add nothing, and locks and rate limits, which hold off and count the callers of this process
    alone. A service of one process, and tests that swap the shared backend for memory, can
    silence it alone: ``filterwarnings = ["ignore::pashe.errors.OneProcessWarning"]``.
    """
