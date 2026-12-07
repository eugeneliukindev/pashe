"""The WSGI middleware over a bare WSGI application with a sync cache."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

import httpx
import pytest

import pashe
from pashe import Cache, RateLimiter
from pashe.backends import MemoryBackend
from pashe.limits import FixedWindow
from pashe.options import Stale
from pashe.web import Sharing, TagHeader
from pashe.wsgi import CacheHeadersMiddleware, RateLimitMiddleware
from tests.harness.helpers import Source

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator
    from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

    from tests.harness.helpers import Clock, NewCache


@pytest.fixture
def client(clock: Clock, new_cache: NewCache) -> Iterator[httpx.Client]:
    with httpx.Client(transport=httpx.WSGITransport(app=_app(new_cache(clock=clock))), base_url="http://test") as http:
        yield http


def test_a_cached_response_says_how_long_it_stays_fresh(client: httpx.Client) -> None:
    first = client.get("/users/1")
    assert first.json() == {"id": 1}
    assert first.headers["cache-control"] == "private, max-age=60"
    assert first.headers["cache-status"] == "pashe; fwd=miss; ttl=60"
    assert client.get("/users/1").headers["cache-status"] == "pashe; hit; ttl=60"


def test_an_unchanged_response_is_answered_304(client: httpx.Client) -> None:
    tag = client.get("/users/1").headers["etag"]
    unchanged = client.get("/users/1", headers={"If-None-Match": tag})
    assert unchanged.status_code == 304
    assert not unchanged.content
    assert unchanged.headers["etag"] == tag
    assert "content-length" not in unchanged.headers


def test_a_response_without_length_passes_as_it_is(client: httpx.Client) -> None:
    response = client.get("/stream")
    assert response.content == b"ab"
    assert "etag" not in response.headers


def test_only_get_is_touched(client: httpx.Client) -> None:
    response = client.post("/users/1")
    assert response.json() == {"id": 1}
    assert "etag" not in response.headers


def test_a_stream_closed_before_its_first_chunk_closes_the_application() -> None:
    closed: list[bool] = []

    class Body:
        def close(self) -> None:
            closed.append(True)

        def __iter__(self) -> Iterator[bytes]:
            yield b"a"

    def application(_: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        start_response("200 OK", [("Content-Type", "text/plain")])
        return Body()

    body = CacheHeadersMiddleware(application)({"REQUEST_METHOD": "GET"}, lambda *_: lambda _: None)
    body.close()  # type: ignore[attr-defined]  # the server closes a body that has close, as PEP 3333 says
    assert closed == [True]


def test_a_request_with_no_cache_it_is_allowed_refreshes_its_results(clock: Clock, new_cache: NewCache) -> None:
    source = Source()
    cache = new_cache(clock=clock)

    @cache(ttl=60, key="user")
    def get_user() -> dict[str, int]:
        return source(1)

    def application(_environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        body = json.dumps(get_user()).encode()
        start_response("200 OK", [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
        return [body]

    app = CacheHeadersMiddleware(application, bypass_when=lambda environ: "HTTP_X_ROLE" in environ)
    with httpx.Client(transport=httpx.WSGITransport(app=app), base_url="http://test") as http:
        http.get("/")

        response = http.get("/", headers={"Cache-Control": "no-cache", "X-Role": "staff"})

    assert source.calls == 2
    assert response.headers["cache-status"] == "pashe; fwd=request; ttl=60"


def test_a_request_that_asked_nothing_is_not_told_it_reloaded_under_an_outer_no_cache(
    clock: Clock, new_cache: NewCache
) -> None:
    source = Source()
    cache = new_cache(clock=clock)

    @cache(ttl=60, key="user")
    def get_user() -> dict[str, int]:
        return source(1)

    def application(_environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        body = json.dumps(get_user()).encode()
        start_response("200 OK", [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
        return [body]

    with pashe.no_cache():
        started, _ = _get(CacheHeadersMiddleware(application))

    assert "fwd=request" not in dict(started)["cache-status"]


def test_the_headers_it_adds_are_str_as_a_wsgi_server_checks(clock: Clock, new_cache: NewCache) -> None:
    headers, _ = _get(validator(_app(new_cache(clock=clock))), "/users/1")

    assert "etag" in dict(headers)


def test_a_body_that_fails_is_closed() -> None:
    body = _FailsAtFirst()
    middleware = CacheHeadersMiddleware(lambda _environ, _start: body)

    with pytest.raises(RuntimeError, match="the body failed"):
        _get(middleware)

    assert body.closed


def test_a_streamed_body_loads_past_the_stored_results_to_its_end(new_cache: NewCache) -> None:
    source = Source()
    cache = new_cache()

    @cache(ttl=60)
    def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    get_user(1)

    def stream(_environ: WSGIEnvironment, start_response: StartResponse) -> Iterator[bytes]:
        start_response("200 OK", [("Content-Type", "text/plain")])
        for _ in range(2):
            yield json.dumps(get_user(1)).encode()

    _get(CacheHeadersMiddleware(stream, bypass_when=lambda _environ: True), CACHE_CONTROL="no-cache")

    assert source.calls == 3


def test_a_response_tells_the_stale_windows_of_its_results(clock: Clock, new_cache: NewCache) -> None:
    with _tagged_client(new_cache(clock=clock), "user:1") as client:
        response = client.get("/")

    assert response.headers["cache-control"] == "public, max-age=60, stale-while-revalidate=30, stale-if-error=600"


@pytest.mark.parametrize(
    ("sharing", "header"),
    [
        pytest.param(Sharing.CDN, "cdn-cache-control", id="cdn"),
        pytest.param(Sharing.SURROGATE, "surrogate-control", id="surrogate"),
    ],
)
def test_a_cdn_header_keeps_the_freshness_from_the_client(
    clock: Clock, sharing: Sharing, header: str, new_cache: NewCache
) -> None:
    with _tagged_client(new_cache(clock=clock), "user:1", sharing=sharing, tag_header=TagHeader.CACHE_TAG) as client:
        response = client.get("/")

    assert response.headers["cache-control"] == "no-cache"
    assert response.headers[header] == "max-age=60, stale-while-revalidate=30, stale-if-error=600"
    assert response.headers["cache-tag"] == "user:1"


def test_a_tag_the_header_cannot_name_keeps_the_response_from_shared_caches(clock: Clock, new_cache: NewCache) -> None:
    with _tagged_client(new_cache(clock=clock), "user 1", tag_header=TagHeader.SURROGATE_KEY) as client:
        response = client.get("/")

    assert response.headers["cache-control"].startswith("private, ")
    assert "surrogate-key" not in response.headers


@pytest.mark.parametrize(
    "tag",
    [
        pytest.param("product:\u0416", id="not-ascii"),
        pytest.param("x" * 1025, id="longer-than-1024-characters"),
    ],
)
def test_a_tag_no_purge_takes_keeps_the_response_from_shared_caches(
    clock: Clock, tag: str, new_cache: NewCache
) -> None:
    with _tagged_client(new_cache(clock=clock), tag, tag_header=TagHeader.CACHE_TAG) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.headers["cache-control"].startswith("private, ")
    assert "cache-tag" not in response.headers


def test_a_response_to_an_authorized_request_is_private(clock: Clock, new_cache: NewCache) -> None:
    with _tagged_client(new_cache(clock=clock), "user:1") as client:
        response = client.get("/", headers={"Authorization": "Bearer token"})

    assert response.headers["cache-control"].startswith("private, ")


@pytest.mark.parametrize(
    "sharing",
    [
        pytest.param(Sharing.PUBLIC, id="public"),
        pytest.param(Sharing.CDN, id="cdn"),
    ],
)
def test_a_response_that_sets_a_cookie_is_kept_by_no_shared_cache(
    clock: Clock, sharing: Sharing, new_cache: NewCache
) -> None:
    with _tagged_client(
        new_cache(clock=clock), "user:1", sharing=sharing, response_headers=[("Set-Cookie", "session=1")]
    ) as client:
        response = client.get("/")

    assert response.headers["cache-control"].startswith(("private, ", "no-cache"))
    assert response.headers.get("cdn-cache-control", "no-store") == "no-store"


def test_a_request_over_its_limit_is_answered_429_and_never_reaches_the_application(clock: Clock) -> None:
    reached: list[str] = []

    def application(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        reached.append(environ["PATH_INFO"])
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"ok"]

    limiter = RateLimiter(MemoryBackend(clock=clock), clock=clock)
    limited = RateLimitMiddleware(
        application, limiter=limiter, limit=FixedWindow(calls=1, per=60), key=lambda environ: environ["REMOTE_ADDR"]
    )
    with httpx.Client(transport=httpx.WSGITransport(app=limited), base_url="http://test") as client:
        allowed, refused = client.get("/a"), client.get("/b")

    assert (allowed.status_code, allowed.headers["ratelimit-remaining"]) == (200, "0")
    assert (refused.status_code, refused.headers["retry-after"], refused.text) == (429, "60", "Too Many Requests")
    assert reached == ["/a"]


def test_vary_names_the_headers_a_response_differs_by_after_those_of_the_application(
    clock: Clock, new_cache: NewCache
) -> None:
    with _tagged_client(
        new_cache(clock=clock), "user:1", vary=["Accept-Language"], response_headers=[("Vary", "Accept")]
    ) as client:
        response = client.get("/")

    assert response.headers.get_list("vary") == ["Accept, Accept-Language"]


class _FailsAtFirst:
    """A body that fails when iterated, and tells whether it was closed."""

    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True

    def __iter__(self) -> Iterator[bytes]:
        msg = "the body failed"
        raise RuntimeError(msg)


def _app(cache: Cache) -> CacheHeadersMiddleware:
    @cache(ttl=60, key="user:{user_id}")
    def get_user(user_id: int) -> dict[str, int]:
        return {"id": user_id}

    def stream(start_response: StartResponse) -> Iterator[bytes]:
        start_response("200 OK", [("Content-Type", "text/plain")])
        yield b"a"
        yield b"b"

    def application(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        if environ["PATH_INFO"] == "/stream":
            return stream(start_response)
        body = json.dumps(get_user(1)).encode()
        start_response("200 OK", [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
        return [body]

    return CacheHeadersMiddleware(application)


def _get(
    application: WSGIApplication,
    path: str = "/",
    **headers: str,
) -> tuple[list[tuple[str, str]], bytes]:
    """Run application on a GET of path as a WSGI server does; return the headers it started and the body."""
    environ: WSGIEnvironment = {
        "PATH_INFO": path,
        "SCRIPT_NAME": "",
        "QUERY_STRING": "",
        **{f"HTTP_{name}": value for name, value in headers.items()},
    }
    setup_testing_defaults(environ)
    started: list[list[tuple[str, str]]] = []
    chunks: list[bytes] = []

    def start_response(
        _status: str,
        sent: list[tuple[str, str]],
        _exc_info: object = None,
        /,
    ) -> Callable[[bytes], object]:
        started.append(sent)
        return chunks.append

    body = application(environ, start_response)
    try:
        # a write while it iterates lands between the parts of the body, in order
        chunks.extend(body)
        whole = b"".join(chunks)
    finally:
        getattr(body, "close", lambda: None)()
    return started[0], whole


def _tagged_client(
    cache: Cache,
    tag: str,
    *,
    response_headers: list[tuple[str, str]] | None = None,
    **options: Any,
) -> httpx.Client:
    """A client of an application whose response is one cached call of cache, tagged tag, with stale windows."""

    @cache(ttl=60, key="user:1", tags=[tag], stale=Stale(while_revalidate=30, if_error=600))
    def get_user() -> dict[str, int]:
        return {"id": 1}

    def application(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:  # noqa: ARG001 - a WSGI application takes it
        body = json.dumps(get_user()).encode()
        start_response(
            "200 OK",
            [("Content-Type", "application/json"), ("Content-Length", str(len(body))), *(response_headers or [])],
        )
        return [body]

    options.setdefault("sharing", Sharing.PUBLIC)
    middleware = CacheHeadersMiddleware(application, **options)
    return httpx.Client(transport=httpx.WSGITransport(app=middleware), base_url="http://test")
