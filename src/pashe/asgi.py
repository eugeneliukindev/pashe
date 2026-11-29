"""ASGI: HTTP caching of GET responses made of cached calls, and rate limits of requests, for any ASGI application.

FastAPI, Starlette, Litestar, Quart and Django under ASGI all take them::

    app.add_middleware(CacheHeadersMiddleware, hook=headers)  # FastAPI, Starlette
    Litestar(route_handlers=[...], middleware=[DefineMiddleware(CacheHeadersMiddleware, hook=headers)])
    application = CacheHeadersMiddleware(application, hook=headers)  # any ASGI application

where headers is the CacheHeadersHook the caches of the application were given.
"""

from __future__ import annotations

import contextlib
import math
from collections.abc import Callable
from http import HTTPMethod, HTTPStatus
from typing import TYPE_CHECKING, Any, Final, final

from pashe import AsyncRateLimiter
from pashe._internal.cache.call import no_cache
from pashe._internal.checks import FUNCTION, validate_type
from pashe._internal.limits import LIMIT, parse_cost
from pashe._internal.web.headers import (  # noqa: WPS235 - the headers of caching are one module, read whole
    Header,
    HeaderPolicy,
    Sharing,
    TagHeader,
    add_cache_headers,
    is_cacheable,
    parse_header_policy,
    parse_if_none_match,
    rate_limit_headers,
    reloads,
)
from pashe._internal.web.hook import CacheHeadersHook
from pashe.errors import RateLimitedError

if TYPE_CHECKING:
    from collections.abc import Awaitable, Iterable, MutableMapping, Sequence

    from pashe._internal.web.headers import Headers
    from pashe.hooks import Outcome
    from pashe.ratelimit import Limit

__all__ = ["CacheHeadersHook", "CacheHeadersMiddleware", "RateLimitMiddleware", "Sharing", "TagHeader"]

_START: Final = "http.response.start"
_BODY: Final = "http.response.body"
_LATIN1: Final = "latin-1"  # the charset of HTTP header bytes in ASGI


@final
class CacheHeadersMiddleware:
    """Tells clients how long a GET response stays valid, and answers 304 when it did not change.

    Every successful GET response gets an ETag of its body, and one that If-None-Match names is
    answered 304 without the body: the endpoint still runs, the body does not travel. A response
    the endpoint made with cached calls also gets Cache-Control, fresh as long as its
    shortest-lived result, unless the endpoint set one, and Cache-Status (RFC 9211). A streamed
    response passes as it is.

    Examples:
        >>> import asyncio
        >>> import httpx
        >>> from fastapi import FastAPI
        >>> from pashe import AsyncCache
        >>> from pashe.asgi import CacheHeadersHook, CacheHeadersMiddleware
        >>> from pashe.backends import AsyncMemoryBackend
        >>> headers = CacheHeadersHook()
        >>> cache = AsyncCache(AsyncMemoryBackend(), hooks=[headers], clock=lambda: 0.0)  # stopped: exact seconds
        >>> @cache(ttl=60, key="rate:{currency}")
        ... async def get_rate(currency: str) -> float:
        ...     return 0.92
        >>> app = FastAPI()
        >>> @app.get("/rates/{currency}")
        ... async def rate(currency: str) -> float:
        ...     return await get_rate(currency)
        >>> app.add_middleware(CacheHeadersMiddleware, hook=headers)
        >>> async def visit_twice() -> tuple[httpx.Response, httpx.Response]:
        ...     async with httpx.AsyncClient(
        ...         transport=httpx.ASGITransport(app=app), base_url="http://shop.example"
        ...     ) as client:
        ...         first = await client.get("/rates/EUR")
        ...         again = await client.get("/rates/EUR", headers={"If-None-Match": first.headers["etag"]})
        ...         return first, again
        >>> first, again = asyncio.run(visit_twice())
        >>> first.headers["cache-control"], first.headers["cache-status"]
        ('private, max-age=60', 'pashe; fwd=miss; ttl=60')

        A client that sends the ETag back gets 304 without the body:

        >>> again.status_code, again.content
        (<HTTPStatus.NOT_MODIFIED: 304>, b'')
    """

    __slots__ = ("_app", "_header_policy", "_honor_no_cache", "_hook")

    def __init__(
        self,
        app: ASGIApp,  # by name too: frameworks make a middleware as cls(app=app, ...)
        *,
        hook: CacheHeadersHook,
        sharing: Sharing = Sharing.PRIVATE,
        tag_header: TagHeader | None = None,
        honor_no_cache: Callable[[Scope], bool] | None = None,
    ) -> None:
        """Wrap app.

        Args:
            app: the ASGI application.
            hook: the hook of the caches the application calls, which records their calls.
            sharing: who may keep a response: PRIVATE, the client only, as cached data may belong
                to one user; PUBLIC, shared caches too; CDN or SURROGATE, a CDN by its own header,
                and the client asks again each time.
            tag_header: the header that names the tags of the cached calls, so a CDN purges
                the responses of a tag; None names none. A response whose tags it cannot name,
                such as a tag with a space, is kept by no shared cache.
            honor_no_cache: given the scope of a request with ``Cache-Control: no-cache``, whether
                it may load past the stored results, which then store what it loaded, as in
                pashe.no_cache; none may by default. Any client can send the header, and every
                such request loads from the source: let only those you trust, such as staff.

        Raises:
            TypeError: app is not an application, hook not a CacheHeadersHook, or sharing not a Sharing.
        """
        validate_type("app", app, FUNCTION)
        validate_type("hook", hook, CacheHeadersHook)
        validate_type("honor_no_cache", honor_no_cache, FUNCTION | None)

        self._app = app
        self._header_policy = parse_header_policy(sharing, tag_header)
        self._hook = hook
        self._honor_no_cache = honor_no_cache

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        """Run the request, and add the headers of caching to a GET response.

        Args:
            scope: the ASGI scope of the connection.
            receive: receives the messages of the request.
            send: sends the messages of the response.
        """
        if scope["type"] != "http" or scope["method"] != HTTPMethod.GET:
            await self._app(scope, receive, send)
            return
        headers = _joined(scope["headers"])
        reload = reloads(
            self._honor_no_cache,
            scope,
            cache_control=headers.get(Header.CACHE_CONTROL),
            pragma=headers.get(Header.PRAGMA),
        )
        with self._hook.recording() as outcomes, no_cache() if reload else contextlib.nullcontext():
            held = _HeldResponse(
                send,
                client_etags=parse_if_none_match(headers.get(Header.IF_NONE_MATCH)),
                outcomes=outcomes,
                header_policy=self._header_policy,
                reload=reload,
            )
            await self._app(scope, receive, held.send)


@final
class RateLimitMiddleware:
    """Counts every HTTP request under the key key gives it, and answers 429 to one over limit.

    A request let through gets the RateLimit-Limit, RateLimit-Remaining and RateLimit-Reset
    headers; one over the limit gets 429 Too Many Requests with Retry-After, and the application
    never sees it. Give it to the whole application, or to one route of a framework that takes
    middleware per route, as Starlette and Litestar do. A route of FastAPI, or a limit by a user
    other dependencies found, takes rate_limit of pashe.contrib.fastapi instead.

    Examples:
        >>> import asyncio
        >>> import httpx
        >>> from starlette.applications import Starlette
        >>> from starlette.middleware import Middleware
        >>> from starlette.responses import PlainTextResponse
        >>> from starlette.routing import Route
        >>> from pashe import AsyncRateLimiter
        >>> from pashe.asgi import RateLimitMiddleware
        >>> from pashe.backends import AsyncMemoryBackend
        >>> from pashe.ratelimit import FixedWindow
        >>> limiter = AsyncRateLimiter(AsyncMemoryBackend())
        >>> def client_ip(scope) -> str:
        ...     # behind a proxy, set by uvicorn --forwarded-allow-ips; never the first X-Forwarded-For, which the client writes
        ...     return f"ip:{scope['client'][0]}"
        >>> async def home(request) -> PlainTextResponse:
        ...     return PlainTextResponse("ok")
        >>> app = Starlette(
        ...     routes=[Route("/", home)],
        ...     middleware=[
        ...         Middleware(RateLimitMiddleware, limiter=limiter, limit=FixedWindow(calls=1, per=60), key=client_ip)
        ...     ],
        ... )
        >>> async def visit_twice() -> tuple[httpx.Response, httpx.Response]:
        ...     async with httpx.AsyncClient(
        ...         transport=httpx.ASGITransport(app=app), base_url="http://shop.example"
        ...     ) as client:
        ...         return await client.get("/"), await client.get("/")
        >>> allowed, refused = asyncio.run(visit_twice())
        >>> allowed.headers["ratelimit-remaining"]
        '0'
        >>> refused.status_code, refused.text
        (<HTTPStatus.TOO_MANY_REQUESTS: 429>, 'Too Many Requests')
    """

    __slots__ = ("_app", "_cost", "_fail_open", "_key", "_limit", "_limiter")

    def __init__(
        self,
        app: ASGIApp,  # by name too: frameworks make a middleware as cls(app=app, ...)
        *,
        limiter: AsyncRateLimiter,
        limit: Limit,
        key: Callable[[Scope], str],
        cost: int = 1,
        fail_open: bool = True,
    ) -> None:
        """Wrap app.

        Args:
            app: the ASGI application, or the route.
            limiter: counts the requests in its backend.
            limit: the limit, such as ``SlidingWindow.per_minute(100)``.
            key: what a request counts under, from its scope, such as the address of its client;
                required, as behind a proxy the address of the connection is the address of the proxy.
            cost: how many calls a request counts as.
            fail_open: let a request through when the backend fails; off, it raises BackendError.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: cost is not from 1 to the calls of the limit.
        """
        validate_type("app", app, FUNCTION)
        validate_type("limiter", limiter, AsyncRateLimiter)
        validate_type("limit", limit, LIMIT)
        validate_type("key", key, FUNCTION)
        validate_type("fail_open", fail_open, bool)

        self._app = app
        self._limiter = limiter
        self._limit = limit
        self._key = key
        self._cost = parse_cost(limit, cost)
        self._fail_open = fail_open

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        """Count the request, and run it or refuse it.

        Args:
            scope: the ASGI scope of the connection.
            receive: receives the messages of the request.
            send: sends the messages of the response.
        """
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        try:
            state = await self._limiter.count(self._limit, self._key(scope), cost=self._cost, fail_open=self._fail_open)
        except RateLimitedError as error:
            await _refuse(send, error.retry_after_seconds)
            return
        if state is None:  # the backend failed and the request goes through uncounted
            await self._app(scope, receive, send)
            return
        told = _RateLimitHeadersSender(send, _encoded(rate_limit_headers(state).items()))
        await self._app(scope, receive, told.send)


type ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


# The types of the ASGI specification, by the names starlette.types gives them.
type Scope = MutableMapping[str, Any]  # what the server tells of a connection: its type, method, path and headers


type Message = MutableMapping[str, Any]  # an event of the connection, such as http.response.start


type Receive = Callable[[], Awaitable[Message]]


type Send = Callable[[Message], Awaitable[None]]


@final
class _HeldResponse:
    __slots__ = ("_client_etags", "_header_policy", "_outcomes", "_reload", "_send", "_start")

    def __init__(
        self,
        send: Send,
        *,
        client_etags: frozenset[str],
        outcomes: Sequence[Outcome],
        header_policy: HeaderPolicy,
        reload: bool,
    ) -> None:
        self._send = send
        self._client_etags = client_etags
        self._outcomes = outcomes  # filled while the endpoint runs, read when the body is whole
        self._header_policy = header_policy
        self._reload = reload

        self._start: Message | None = None

    async def send(self, message: Message) -> None:
        kind = message["type"]
        if kind == _START and is_cacheable(message["status"]):
            self._start = message
        elif kind == _BODY and self._start is not None and not message.get("more_body", False):
            await self._finish(self._start, message.get("body", b""))
        else:  # a streamed body, an error or an extension such as pathsend: no ETag for it
            if self._start is not None:  # the start held back goes first
                await self._send(self._start)
                self._start = None
            await self._send(message)

    async def _finish(self, start: Message, whole: bytes) -> None:
        self._start = None
        status, headers, body = add_cache_headers(
            start["status"],
            _decoded(start.get("headers", [])),
            whole,
            client_etags=self._client_etags,
            outcomes=self._outcomes,
            header_policy=self._header_policy,
            reload=self._reload,
        )

        start["status"] = status
        start["headers"] = _encoded(headers)
        await self._send(start)
        await self._send({"type": _BODY, "body": body})


@final
class _RateLimitHeadersSender:
    # sends the response with the RateLimit headers of the request added to its start
    __slots__ = ("_headers", "_send")

    def __init__(self, send: Send, headers: list[tuple[bytes, bytes]]) -> None:
        self._send = send
        self._headers = headers

    async def send(self, message: Message) -> None:
        if message["type"] == _START:
            message["headers"] = [*message.get("headers", []), *self._headers]
        await self._send(message)


def _joined(raw: Iterable[tuple[bytes, bytes]]) -> dict[str, str]:
    # one value a name, repeated lines joined with commas, as a WSGI server joins them
    joined: dict[str, str] = {}
    for name, value in _decoded(raw):
        joined[name] = f"{joined[name]},{value}" if name in joined else value
    return joined


def _decoded(raw: Iterable[tuple[bytes, bytes]]) -> Headers:
    return [(name.decode(_LATIN1), value.decode(_LATIN1)) for name, value in raw]


def _encoded(headers: Iterable[tuple[str, str]]) -> list[tuple[bytes, bytes]]:
    return [(name.encode(_LATIN1), value.encode(_LATIN1)) for name, value in headers]


async def _refuse(send: Send, retry_after: float) -> None:
    body = b"Too Many Requests"
    headers = [
        (Header.RETRY_AFTER, str(math.ceil(retry_after))),
        (Header.CONTENT_TYPE, "text/plain; charset=utf-8"),
        (Header.CONTENT_LENGTH, str(len(body))),
    ]
    await send({"type": _START, "status": HTTPStatus.TOO_MANY_REQUESTS, "headers": _encoded(headers)})
    await send({"type": _BODY, "body": body})
