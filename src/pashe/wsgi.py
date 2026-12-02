"""WSGI: HTTP caching of GET responses made of cached calls, and rate limits of requests, for any WSGI application.

Django and Flask under WSGI take it::

    application = CacheHeadersMiddleware(application, hook=headers)
    application = RateLimitMiddleware(application, limiter=limiter, limit=limit, key=client_key)

where headers is the CacheHeadersHook the caches of the application were given.
"""

from __future__ import annotations

import contextlib
import contextvars
import itertools
from http import HTTPMethod, HTTPStatus
from typing import TYPE_CHECKING, Final, final

from pashe import RateLimiter
from pashe._internal.cache.context import no_cache
from pashe._internal.checks import validate_type
from pashe._internal.limits.limiter_base import parse_cost
from pashe._internal.web.headers import (  # noqa: WPS235 - the headers of caching are one module, read whole
    Header,
    Headers,
    Sharing,
    TagHeader,
    add_cache_headers,
    asks_no_cache,
    gets_cache_headers,
    parse_header_policy,
    parse_if_none_match,
    rate_limit_headers,
    too_many_requests,
)
from pashe.errors import RateLimitedError

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterable, Iterator
    from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

    from _typeshed import OptExcInfo

    from pashe._internal.web.hook import CacheHeadersHook
    from pashe.limits import Limit


__all__ = ["CacheHeadersMiddleware", "RateLimitMiddleware"]

# WSGI hands a request header as HTTP_ and its name in upper case, dashes turned into underscores.
_IF_NONE_MATCH: Final = "HTTP_IF_NONE_MATCH"
_CACHE_CONTROL: Final = "HTTP_CACHE_CONTROL"
_PRAGMA: Final = "HTTP_PRAGMA"
_AUTHORIZATION: Final = "HTTP_AUTHORIZATION"


@final
class CacheHeadersMiddleware:
    """Tells clients how long a GET response stays valid, and answers 304 when it did not change.

    It does what pashe.asgi.CacheHeadersMiddleware does. A response without
    Content-Length may be streamed, so it passes as it is.

    Examples:
        >>> from wsgiref.util import setup_testing_defaults
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.web import CacheHeadersHook
        >>> from pashe.wsgi import CacheHeadersMiddleware
        >>> headers = CacheHeadersHook()
        >>> cache = Cache(MemoryBackend(), hooks=[headers], clock=lambda: 0.0)  # stopped: exact seconds
        >>> @cache(ttl=60, key="rate:{currency}")
        ... def get_rate(currency: str) -> str:
        ...     return "0.92"
        >>> def application(environ, start_response):
        ...     body = get_rate("EUR").encode()
        ...     start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", str(len(body)))])
        ...     return [body]
        >>> application = CacheHeadersMiddleware(application, hook=headers)
        >>> environ = {}
        >>> setup_testing_defaults(environ)
        >>> def start_response(status, response_headers, exc_info=None):
        ...     print(status, dict(response_headers)["cache-control"])
        >>> application(environ, start_response)
        200 OK private, max-age=60
        [b'0.92']
    """

    __slots__ = ("_app", "_bypass_when", "_header_policy", "_hook")

    def __init__(
        self,
        app: WSGIApplication,
        /,
        *,
        hook: CacheHeadersHook,
        sharing: Sharing = Sharing.PRIVATE,
        tag_header: TagHeader | None = None,
        vary: list[str] | tuple[str, ...] = (),
        bypass_when: Callable[[WSGIEnvironment], bool] | None = None,
    ) -> None:
        """Wrap app.

        Args:
            app: the WSGI application.
            hook: the hook of the caches the application calls, which records their calls.
            sharing: who may keep a response: PRIVATE, the client only, as cached data may belong
                to one user; PUBLIC, shared caches too; CDN or SURROGATE, a CDN by its own header,
                and the client asks again each time.
            tag_header: the header that names the tags of the cached calls, so a CDN purges
                the responses of a tag; None names none. A response whose tags it cannot name,
                such as a tag with a space, is kept by no shared cache.
            vary: the request headers a response of the application differs by, such as
                ``["Accept-Language"]``, named in its Vary, so a shared cache keeps one copy of each.
            bypass_when: given the environment of a request with ``Cache-Control: no-cache``,
                whether it may load past the stored results, which then store what it loaded, as
                in pashe.no_cache; none may by default. Any client can send the header, and every
                such request loads from the source: let only those you trust, such as staff.

        Raises:
            TypeError: vary is not a list or a tuple of str.
        """
        self._app = app
        self._header_policy = parse_header_policy(sharing, tag_header, vary)
        self._hook = hook
        self._bypass_when = bypass_when

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:  # noqa: WPS210 - one request, start to end
        """Run the request, and add the headers of caching to a GET response.

        Args:
            environ: the WSGI environment of the request.
            start_response: starts the response.

        Returns:
            The body of the response.
        """
        if environ["REQUEST_METHOD"] != HTTPMethod.GET:
            return self._app(environ, start_response)
        started = _StartedResponse()
        no_cache_asked = asks_no_cache(
            self._bypass_when, environ, cache_control=environ.get(_CACHE_CONTROL), pragma=environ.get(_PRAGMA)
        )
        with self._hook.recording() as outcomes, no_cache() if no_cache_asked else contextlib.nullcontext():
            app_iter = self._app(environ, started.start_response)
            with _closed_if_it_fails(app_iter):
                chunks = iter(app_iter)
                head = [
                    *started.written,
                    *itertools.islice(chunks, 1),
                ]
                code = int(started.status.split(maxsplit=1)[0])

                # Only a whole body has an ETag: one without its length streams through as it is.
                if not gets_cache_headers(code) or all(
                    name.lower() != Header.CONTENT_LENGTH for name, _ in started.headers
                ):
                    start_response(started.status, started.headers, started.exc_info)
                    return _StreamedBody(head, chunks, app_iter, context=contextvars.copy_context())
            try:
                body = b"".join([*head, *chunks])
            finally:
                _close(app_iter)

            response = add_cache_headers(
                code,
                started.headers,
                body,
                client_etags=parse_if_none_match(environ.get(_IF_NONE_MATCH)),
                outcomes=outcomes,
                header_policy=self._header_policy,
                no_cache_asked=no_cache_asked,
                authorized=_AUTHORIZATION in environ,
            )
        start_response(f"{response.status} {HTTPStatus(response.status).phrase}", response.headers, started.exc_info)
        return [response.body]


@final
class RateLimitMiddleware:
    """Counts every HTTP request under the key key gives it, and answers 429 to one over limit.

    A request let through gets the RateLimit-Limit, RateLimit-Remaining and RateLimit-Reset
    headers; one over the limit gets 429 Too Many Requests with Retry-After, and the application
    never sees it.

    Examples:
        >>> import httpx
        >>> from pashe import RateLimiter
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.limits import FixedWindow
        >>> from pashe.wsgi import RateLimitMiddleware
        >>> def home(environ, start_response):
        ...     start_response("200 OK", [("Content-Type", "text/plain")])
        ...     return [b"ok"]
        >>> def client_ip(environ) -> str:
        ...     # behind a proxy, as gunicorn --forwarded-allow-ips sets it; never the first X-Forwarded-For
        ...     return f"ip:{environ['REMOTE_ADDR']}"
        >>> app = RateLimitMiddleware(
        ...     home, limiter=RateLimiter(MemoryBackend()), limit=FixedWindow(calls=1, per=60), key=client_ip
        ... )
        >>> with httpx.Client(transport=httpx.WSGITransport(app=app), base_url="http://shop.example") as client:
        ...     allowed, refused = client.get("/"), client.get("/")
        >>> allowed.headers["ratelimit-remaining"]
        '0'
        >>> refused.status_code, refused.text
        (429, 'Too Many Requests')
    """

    __slots__ = ("_app", "_cost", "_fail_open", "_key", "_limit", "_limiter")

    def __init__(
        self,
        app: WSGIApplication,
        *,
        limiter: RateLimiter,
        limit: Limit,
        key: Callable[[WSGIEnvironment], str],
        cost: int = 1,
        fail_open: bool = True,
    ) -> None:
        """Wrap app.

        Args:
            app: the WSGI application.
            limiter: counts the requests in its backend.
            limit: the limit, such as ``SlidingWindow.per_minute(100)``.
            key: what a request counts under, from its environment, such as the address of its client;
                required, as behind a proxy the address of the connection is the address of the proxy.
            cost: how many calls a request counts as.
            fail_open: let a request through when the backend fails; off, it raises BackendError.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: cost is not from 1 to the calls of the limit.
        """
        validate_type("limiter", limiter, RateLimiter)

        self._app = app
        self._limiter = limiter
        self._limit = limit
        self._key = key
        self._cost = parse_cost(limit, cost)
        self._fail_open = fail_open

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        """Count the request, and run it or refuse it.

        Args:
            environ: the WSGI environment of the request.
            start_response: starts the response.

        Returns:
            The body of the response.
        """
        try:
            state = self._limiter.count(self._limit, self._key(environ), cost=self._cost, fail_open=self._fail_open)
        except RateLimitedError as error:
            refused = too_many_requests(error.retry_after_seconds)
            start_response(f"{refused.status} {HTTPStatus(refused.status).phrase}", refused.headers)
            return [refused.body]
        # the backend failed and the request goes through uncounted
        if state is None:
            return self._app(environ, start_response)
        told = _RateLimitHeadersStart(start_response, list(rate_limit_headers(state).items()))
        return self._app(environ, told.start_response)


@final
class _RateLimitHeadersStart:
    # starts the response with the RateLimit headers of the request added to it
    __slots__ = ("_headers", "_start_response")

    def __init__(self, start_response: StartResponse, headers: Headers) -> None:
        self._start_response = start_response
        self._headers = headers

    def start_response(
        self,
        status: str,
        headers: list[tuple[str, str]],
        exc_info: OptExcInfo | None = None,
        /,
    ) -> Callable[[bytes], object]:
        return self._start_response(status, [*headers, *self._headers], exc_info)


@final
class _StartedResponse:
    __slots__ = ("exc_info", "headers", "status", "written")

    def __init__(self) -> None:
        self.status = ""
        self.headers: Headers = []
        self.exc_info: OptExcInfo | None = None
        self.written: list[bytes] = []

    def start_response(
        self,
        status: str,
        headers: Headers,
        exc_info: OptExcInfo | None = None,
        /,
    ) -> Callable[[bytes], object]:
        self.status = status
        self.headers = headers
        self.exc_info = exc_info
        return self.written.append


@final
class _StreamedBody:
    # the body that streams after the middleware returned, still in the context of the request, as no_cache
    __slots__ = ("_app_iter", "_chunks", "_context")

    def __init__(
        self,
        head: list[bytes],
        chunks: Iterator[bytes],
        app_iter: Iterable[bytes],
        *,
        context: contextvars.Context,
    ) -> None:
        self._chunks = itertools.chain(head, chunks)
        self._app_iter = app_iter
        self._context = context

    def close(self) -> None:
        _close(self._app_iter)

    def __iter__(self) -> Iterator[bytes]:
        return self

    def __next__(self) -> bytes:
        return self._context.run(next, self._chunks)


@contextlib.contextmanager
def _closed_if_it_fails(app_iter: Iterable[bytes]) -> Generator[None]:
    # closed whatever fails before the body is handed on, as PEP 3333 asks: Django finishes a request in close
    try:
        yield
    except BaseException:
        _close(app_iter)
        raise


def _close(app_iter: Iterable[bytes]) -> None:
    close = getattr(app_iter, "close", None)
    if close is not None:
        close()
