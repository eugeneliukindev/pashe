"""Errors of caches in Sentry through sentry_sdk: the sentry extra."""

from __future__ import annotations

__all__ = ["SentryHook"]

from typing import TYPE_CHECKING, Final, final, override

from pashe.errors import MissingExtraError
from pashe.hooks import Hook

try:
    import sentry_sdk
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "sentry", name=error.name) from error

if TYPE_CHECKING:
    from pashe.hooks import CircuitEvent, ErrorEvent

_CATEGORY: Final = "pashe"


@final
class SentryHook(Hook):
    """A hook that leaves every error a cache works around as a breadcrumb in Sentry.

    Such an error, as a backend that is down, raises nothing: the call is answered all the
    same. As a breadcrumb it shows in the next event the application sends, such as the error of
    a request, with ``pashe.operation`` and ``error.type``. The key is left out, as it may name
    a user. A CircuitBreaker given the hook leaves a breadcrumb when it opens and closes. Call
    sentry_sdk.init as you would without it.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.contrib.sentry import SentryHook
        >>> cache = Cache(MemoryBackend(), hooks=[SentryHook()])
    """

    __slots__ = ("_capture_errors",)

    def __init__(self, *, capture_errors: bool = False) -> None:
        """Create the hook.

        Args:
            capture_errors: send every such error as an event of its own too, with the tag
                ``pashe.operation`` and the text of the error; off by default, as a backend that is
                down would send one per call.
        """
        self._capture_errors = capture_errors

    @override
    def on_error(self, event: ErrorEvent, /) -> None:
        sentry_sdk.add_breadcrumb(
            category=_CATEGORY,
            level="warning",
            message=f"{event.operation}: {event.error_type}",  # not its text, which may name the key
            data={"pashe.operation": event.operation.value, "error.type": event.error_type},
        )
        if self._capture_errors:
            sentry_sdk.capture_exception(event.error, tags={"pashe.operation": event.operation.value})

    @override
    def on_circuit(self, event: CircuitEvent, /) -> None:
        sentry_sdk.add_breadcrumb(
            category=_CATEGORY,
            level="warning" if event.open else "info",
            message=f"the breaker of a backend is {event.state}",
            data={"pashe.circuit.state": event.state, "failures": event.failures},
        )
