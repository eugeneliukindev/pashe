"""FastAPI: rate limits of routes; the fastapi extra.

The headers of caching come from pashe.asgi, with its CacheHeadersHook::

    headers = CacheHeadersHook()
    cache = AsyncCache(backend, hooks=[headers])
    limiter = AsyncRateLimiter(backend)
    app = FastAPI()
    app.add_middleware(CacheHeadersMiddleware, hook=headers)


    @app.get("/search", dependencies=[Depends(rate_limit(limiter, SlidingWindow.per_minute(100), key=client_key))])
    async def search() -> list[Result]: ...
"""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from pashe import AsyncRateLimiter
from pashe._internal.checks import validate_type
from pashe._internal.limits.limiter_base import parse_cost
from pashe._internal.web.headers import rate_limit_headers, too_many_requests
from pashe.errors import MissingExtraError, RateLimitedError
from pashe.limits import RateLimitState  # noqa: TC001 - FastAPI reads the annotations of a dependency at runtime

try:  # noqa: WPS229 - the imports of one extra fail together
    from fastapi import Request, Response  # noqa: TC002 - FastAPI reads the annotations of a dependency at runtime
    from fastapi.responses import PlainTextResponse
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "fastapi", name=error.name) from error

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.limits import Limit

__all__ = ["rate_limit", "rate_limited"]


@final
class rate_limit:  # noqa: N801 - a dependency is named as what it does, as Depends(rate_limit(...)) reads
    """A dependency that counts a request under the key key gives it, and tells what is left in RateLimit headers.

    Over the limit it raises RateLimitedError: answer it with an exception handler of the app.
    It runs with the route, so its key may read what other dependencies made, such as the user.
    For every request of the application, take RateLimitMiddleware of pashe.asgi.

    Examples:
        >>> from fastapi import Depends, FastAPI, Request
        >>> from pashe import AsyncRateLimiter
        >>> from pashe.backends import AsyncMemoryBackend
        >>> from pashe.contrib.fastapi import rate_limit
        >>> from pashe.limits import SlidingWindow
        >>> limiter = AsyncRateLimiter(AsyncMemoryBackend())
        >>> app = FastAPI()
        >>> def client_key(request: Request) -> str:
        ...     # behind a proxy, set by uvicorn --forwarded-allow-ips; never the first X-Forwarded-For, which the client writes
        ...     return f"ip:{request.client.host}"
        >>> @app.get(
        ...     "/search", dependencies=[Depends(rate_limit(limiter, SlidingWindow.per_minute(100), key=client_key))]
        ... )
        ... async def search() -> list[str]:
        ...     return []
        >>> import asyncio
        >>> import httpx
        >>> async def search_once() -> str:
        ...     transport = httpx.ASGITransport(app=app)
        ...     client_ip = {"x-forwarded-for": "203.0.113.7"}
        ...     async with httpx.AsyncClient(transport=transport, base_url="http://shop", headers=client_ip) as client:
        ...         response = await client.get("/search")
        ...     return response.headers["ratelimit-remaining"]
        >>> asyncio.run(search_once())
        '99'
    """

    __slots__ = ("_cost", "_fail_open", "_key", "_limit", "_limiter")

    def __init__(
        self,
        limiter: AsyncRateLimiter,
        limit: Limit,
        /,
        *,
        key: Callable[[Request], str],
        cost: int = 1,
        fail_open: bool = True,
    ) -> None:
        """Count requests against limit with limiter.

        Args:
            limiter: counts the requests in its backend.
            limit: the limit, such as ``SlidingWindow.per_minute(100)``.
            key: what to count a request under, such as the address of its client; required, as
                behind a proxy the address of the connection is the address of the proxy.
            cost: how many calls a request counts as.
            fail_open: let a request through when the backend fails; off, raise BackendError.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: cost is not from 1 to the calls of the limit.
        """
        validate_type("limiter", limiter, AsyncRateLimiter)
        cost = parse_cost(limit, cost)

        self._limiter = limiter
        self._limit = limit
        self._key = key
        self._cost = cost
        self._fail_open = fail_open

    async def __call__(self, request: Request, response: Response) -> RateLimitState | None:
        """Count the request; FastAPI calls it for every request of the route.

        Args:
            request: the request.
            response: the response, which gets the RateLimit headers.

        Returns:
            What is left of the limit; None if the backend failed and the request went through.

        Raises:
            RateLimitedError: the request is over the limit.

        Examples:
            An exception handler of the app turns RateLimitedError into a 429.

            >>> import asyncio
            >>> import httpx
            >>> from fastapi import Depends, FastAPI, Request
            >>> from fastapi.responses import JSONResponse
            >>> from pashe import AsyncRateLimiter
            >>> from pashe.backends import AsyncMemoryBackend
            >>> from pashe.contrib.fastapi import rate_limit
            >>> from pashe.errors import RateLimitedError
            >>> from pashe.limits import FixedWindow
            >>> limiter = AsyncRateLimiter(AsyncMemoryBackend())
            >>> app = FastAPI()
            >>> @app.exception_handler(RateLimitedError)
            ... async def rate_limited(request: Request, error: RateLimitedError) -> JSONResponse:
            ...     return JSONResponse({"detail": str(error)}, status_code=429)
            >>> def client_key(request: Request) -> str:
            ...     # behind a proxy, set by uvicorn --forwarded-allow-ips; never the first X-Forwarded-For
            ...     return f"ip:{request.client.host}"
            >>> logins = FixedWindow(calls=1, per=60, ban_for=300)
            >>> @app.post("/login", dependencies=[Depends(rate_limit(limiter, logins, key=client_key))])
            ... async def login() -> str:
            ...     return "ok"
            >>> async def log_in_twice() -> list[tuple[int, str]]:
            ...     transport = httpx.ASGITransport(app=app)
            ...     client_ip = {"x-forwarded-for": "203.0.113.7"}
            ...     async with httpx.AsyncClient(
            ...         transport=transport, base_url="http://shop", headers=client_ip
            ...     ) as client:
            ...         responses = [await client.post("/login"), await client.post("/login")]
            ...     return [(response.status_code, response.text) for response in responses]
            >>> asyncio.run(log_in_twice())
            [(200, '"ok"'), (429, '{"detail":"rate limited, retry after 300.000s"}')]
        """
        state = await self._limiter.count(self._limit, self._key(request), cost=self._cost, fail_open=self._fail_open)
        if state is not None:
            response.headers.update(rate_limit_headers(state))
        return state


async def rate_limited(request: Request, error: Exception) -> PlainTextResponse:  # noqa: ARG001 - FastAPI passes it
    """Answer a RateLimitedError of rate_limit with 429 Too Many Requests, as RateLimitMiddleware answers.

    Give it to the application: ``app.add_exception_handler(RateLimitedError, rate_limited)``. Write a handler of
    your own for another body, such as JSON.

    Args:
        request: the request that was refused.
        error: the RateLimitedError, which tells when to come back.

    Returns:
        429 with Retry-After, in whole seconds rounded up.

    Raises:
        TypeError: error is not a RateLimitedError, as a handler of another error would get.

    Examples:
        >>> import asyncio
        >>> import httpx
        >>> from fastapi import Depends, FastAPI
        >>> from pashe import AsyncRateLimiter
        >>> from pashe.backends import AsyncMemoryBackend
        >>> from pashe.contrib.fastapi import rate_limit, rate_limited
        >>> from pashe.errors import RateLimitedError
        >>> from pashe.limits import FixedWindow
        >>> limiter = AsyncRateLimiter(AsyncMemoryBackend())
        >>> app = FastAPI()
        >>> app.add_exception_handler(RateLimitedError, rate_limited)
        >>> once = rate_limit(limiter, FixedWindow(calls=1, per=60), key=lambda request: "everyone")
        >>> @app.get("/", dependencies=[Depends(once)])
        ... async def home() -> str:
        ...     return "ok"
        >>> async def get_twice() -> list[tuple[int, str | None]]:
        ...     transport = httpx.ASGITransport(app=app)
        ...     async with httpx.AsyncClient(transport=transport, base_url="http://shop") as client:
        ...         responses = [await client.get("/"), await client.get("/")]
        ...     return [(response.status_code, response.headers.get("retry-after")) for response in responses]
        >>> asyncio.run(get_twice())
        [(200, None), (429, '60')]
    """
    if not isinstance(error, RateLimitedError):
        msg = f"rate_limited answers a RateLimitedError, not {type(error).__name__}"
        raise TypeError(msg)
    refused = too_many_requests(error.retry_after_seconds)
    return PlainTextResponse(refused.body, status_code=refused.status, headers=dict(refused.headers))
