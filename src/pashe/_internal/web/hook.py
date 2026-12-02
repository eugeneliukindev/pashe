from __future__ import annotations

import contextlib
from contextvars import ContextVar
from typing import TYPE_CHECKING, final, override

from pashe.hooks import Hook

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

    from pashe.hooks import Outcome


@final
class CacheHeadersHook(Hook):
    """Records the cached calls of each request for CacheHeadersMiddleware, which sets headers from them.

    Give the same hook to every cache the application calls and to the middleware. The calls of a
    cache without it are left out of Cache-Control and Cache-Status; ETag and 304 work either way.
    A call outside a request costs a single lookup.

    Examples:
        >>> from fastapi import FastAPI
        >>> from pashe import AsyncCache
        >>> from pashe.asgi import CacheHeadersMiddleware
        >>> from pashe.web import CacheHeadersHook
        >>> from pashe.backends import AsyncMemoryBackend
        >>> headers = CacheHeadersHook()
        >>> cache = AsyncCache(AsyncMemoryBackend(), hooks=[headers])
        >>> app = FastAPI()
        >>> app.add_middleware(CacheHeadersMiddleware, hook=headers)
    """

    __slots__ = ("_outcomes",)

    def __init__(self) -> None:
        """Create the hook, recording nothing until a middleware starts a request."""
        # A context variable: the threads of sync endpoints a request starts record into it too.
        self._outcomes: ContextVar[list[Outcome] | None] = ContextVar("pashe_request_calls", default=None)

    @override
    def on_call(self, outcome: Outcome, /) -> None:
        outcomes = self._outcomes.get()
        if outcomes is not None:
            outcomes.append(outcome)

    @contextlib.contextmanager
    def recording(self) -> Generator[Sequence[Outcome]]:
        """Record the cached calls of the block, as a middleware does around a request.

        Yields:
            The outcomes of the calls, filled while the block runs.
        """
        outcomes: list[Outcome] = []
        token = self._outcomes.set(outcomes)
        try:
            yield outcomes
        finally:
            self._outcomes.reset(token)
