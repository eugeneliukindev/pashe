from __future__ import annotations

import enum
import hashlib
import math
import re
from dataclasses import dataclass
from http import HTTPStatus
from typing import TYPE_CHECKING, Final, assert_never, final

from pashe._internal.checks import validate_item_types, validate_type
from pashe._internal.web.tags import HEADER_BYTES, is_plain_tag
from pashe.hooks import CacheStatus

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from pashe.hooks import Outcome
    from pashe.limits import RateLimitState

_ETAG_BYTES: Final = 16
_WEAK: Final = "W/"
_ANY: Final = "*"
# an entity tag of RFC 9110, quoted, whose etagc may be a comma or a backslash, or a bare one some servers send
_ENTITY_TAG: Final = re.compile(r'(?:W/)?"[^"]*"|[^,\s]+')
_FRESH_ENOUGH: Final = 1  # max-age counts whole seconds: a result fresh for less is revalidated
_CACHE_NAME: Final = "pashe"
_HIT: Final = "hit"
_MISS: Final = "fwd=miss"
_BY_REQUEST: Final = "fwd=request"

type Headers = list[tuple[str, str]]


@final
@enum.unique
class Header(enum.StrEnum):
    CACHE_CONTROL = "cache-control"
    CACHE_STATUS = "cache-status"
    CDN_CACHE_CONTROL = "cdn-cache-control"
    SURROGATE_CONTROL = "surrogate-control"
    CONTENT_LENGTH = "content-length"
    CONTENT_TYPE = "content-type"
    ETAG = "etag"
    VARY = "vary"
    AUTHORIZATION = "authorization"
    SET_COOKIE = "set-cookie"
    IF_NONE_MATCH = "if-none-match"
    PRAGMA = "pragma"
    RATELIMIT_LIMIT = "ratelimit-limit"
    RATELIMIT_REMAINING = "ratelimit-remaining"
    RATELIMIT_RESET = "ratelimit-reset"
    RETRY_AFTER = "retry-after"


@final
@enum.unique
class CacheControl(enum.StrEnum):
    # The directives of Cache-Control pashe writes (RFC 9111).
    NO_CACHE = "no-cache"
    NO_STORE = "no-store"
    MAX_AGE = "max-age"
    STALE_WHILE_REVALIDATE = "stale-while-revalidate"  # RFC 5861
    STALE_IF_ERROR = "stale-if-error"


@final
@enum.unique
class Sharing(enum.Enum):
    """Who may keep a response, and which header tells a shared cache, such as a CDN, how long.

    The CDN members keep the freshness for the CDN alone: the client gets ``Cache-Control:
    no-cache`` and asks again each time, so a purge of the CDN reaches it at once.

    A response to a request with Authorization, or one that sets a cookie, belongs to one user: whatever the
    sharing, no shared cache keeps it, and it is private to the client.
    """

    PRIVATE = "private"
    """The client alone, as cached data may belong to one user: ``Cache-Control: private``."""
    PUBLIC = "public"
    """The client and every shared cache, for a response the same for everyone: ``Cache-Control: public``."""
    CDN = "cdn"
    """A CDN, by CDN-Cache-Control of RFC 9213, as Cloudflare and Akamai read it."""
    SURROGATE = "surrogate"
    """A CDN, by Surrogate-Control, as Fastly and Varnish read it."""


@final
@enum.unique
class TagHeader(enum.Enum):
    """The header that names the tags of a response for a CDN, which purges a tag by it."""

    SURROGATE_KEY = "surrogate-key"
    """Surrogate-Key of Fastly, tags apart by spaces."""
    CACHE_TAG = "cache-tag"
    """Cache-Tag of Cloudflare, tags apart by commas."""
    EDGE_CACHE_TAG = "edge-cache-tag"
    """Edge-Cache-Tag of Akamai, tags apart by commas."""
    XKEY = "xkey"
    """xkey of the Varnish module, tags apart by spaces."""


_BODY_HEADERS: Final = frozenset((Header.CONTENT_LENGTH, Header.CONTENT_TYPE))  # a 304 has no body they describe


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class HeaderPolicy:
    # what a middleware was told of the headers of caching it adds
    sharing: Sharing
    tag_header: TagHeader | None
    vary: tuple[str, ...]


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class Response:
    # a response with the headers of caching added, or turned into a 304
    status: int
    headers: Headers
    body: bytes


def add_cache_headers(
    status: int,
    headers: Sequence[tuple[str, str]],
    body: bytes,
    *,
    client_etags: frozenset[str],
    outcomes: Sequence[Outcome],
    header_policy: HeaderPolicy,
    no_cache_asked: bool,
    authorized: bool,
) -> Response:
    """``status`` is one cacheable took: the transports check it before they hold the body back.

    ``authorized``: whether the request carries Authorization; such a response, and one that sets a cookie, belongs to
    one user, and no shared cache keeps it.
    """
    present = {name.lower(): value for name, value in headers}
    digest = hashlib.blake2b(body, digest_size=_ETAG_BYTES).hexdigest()
    etag = present.get(Header.ETAG) or f'"{digest}"'
    # .value: a WSGI server, such as wsgiref, takes a name of type str only, not a StrEnum
    full = [*headers, *([] if Header.ETAG in present else [(Header.ETAG.value, etag)])]

    if outcomes and header_policy.vary:
        # one Vary: what the application named, then what the middleware was told
        named = [present[Header.VARY]] if Header.VARY in present else []
        full = [header for header in full if header[0].lower() != Header.VARY]
        full.append((Header.VARY.value, ", ".join(dict.fromkeys([*named, *header_policy.vary]))))
    if outcomes:
        full += _freshness_headers(
            outcomes,
            header_policy,
            has_cache_control=Header.CACHE_CONTROL in present,
            no_cache_asked=no_cache_asked,
            personal=authorized or Header.SET_COOKIE in present,
        )

    if has_matching_etag(client_etags, etag):
        return Response(
            status=HTTPStatus.NOT_MODIFIED,
            headers=[(name, value) for name, value in full if name.lower() not in _BODY_HEADERS],
            body=b"",
        )
    return Response(status=status, headers=full, body=body)


def asks_no_cache[R](
    bypass_when: Callable[[R], bool] | None,
    request: R,
    *,
    cache_control: str | None,
    pragma: str | None,
) -> bool:
    """Whether a request asks past every stored result, and bypass_when lets it.

    Cache-Control: no-cache or the Pragma of HTTP/1.0 asks; max-age=0, which a browser
    sends on a plain refresh, does not.
    """
    if bypass_when is None:
        return False
    asked = _directives(cache_control) | _directives(pragma)
    return CacheControl.NO_CACHE in asked and bypass_when(request)


def gets_cache_headers(status: int) -> bool:
    """Only a 200 gets an ETag and the freshness of its results: another status says nothing they describe."""
    return status == HTTPStatus.OK


def parse_header_policy(sharing: object, tag_header: object, vary: object) -> HeaderPolicy:
    validate_type("vary", vary, list | tuple)
    validate_item_types("vary", vary, str)  # type: ignore[arg-type]  # a list or a tuple: just checked
    return HeaderPolicy(sharing=sharing, tag_header=tag_header, vary=tuple(vary))  # type: ignore[arg-type]  # just checked


def parse_if_none_match(if_none_match: str | None) -> frozenset[str]:
    """The ETags of If-None-Match, without W/: the weak comparison of RFC 9110 counts none."""
    if if_none_match is None:
        return frozenset()
    return frozenset(name.removeprefix(_WEAK) for name in _ENTITY_TAG.findall(if_none_match))


def has_matching_etag(client_etags: frozenset[str], etag: str) -> bool:
    """``client_etags`` as parse_if_none_match gave them."""
    return _ANY in client_etags or etag.removeprefix(_WEAK) in client_etags


def too_many_requests(retry_after_seconds: float) -> Response:
    """The answer to a request over its rate limit: 429, and Retry-After in whole seconds, rounded up, not too early."""
    body = b"Too Many Requests"
    headers = [
        (Header.RETRY_AFTER.value, str(math.ceil(retry_after_seconds))),
        (Header.CONTENT_TYPE.value, "text/plain; charset=utf-8"),
        (Header.CONTENT_LENGTH.value, str(len(body))),
    ]
    return Response(status=HTTPStatus.TOO_MANY_REQUESTS.value, headers=headers, body=body)


def rate_limit_headers(state: RateLimitState) -> dict[str, str]:
    return {
        Header.RATELIMIT_LIMIT.value: str(state.calls),
        Header.RATELIMIT_REMAINING.value: str(state.remaining),
        Header.RATELIMIT_RESET.value: str(math.ceil(state.reset_after_seconds)),
    }


def _directives(value: str | None) -> set[str]:
    """The names of the directives of a header such as Cache-Control, in lower case."""
    return {part.partition("=")[0].strip().lower() for part in (value or "").split(",")}


def _freshness_headers(  # noqa: WPS210, WPS231 - one response, read top down: how fresh, who keeps it, its tags, its status
    outcomes: Sequence[Outcome],
    header_policy: HeaderPolicy,
    *,
    has_cache_control: bool,
    no_cache_asked: bool,
    personal: bool,
) -> Headers:
    """Cache-Control, or the header of a CDN, the tag header and Cache-Status of a response made of cached calls.

    A response is as fresh as its shortest-lived result, and one that was not stored is not fresh. A response whose
    tags its tag header cannot name is kept by no shared cache, which could never purge it; nor is a personal one,
    which would reach another user.
    """
    # How fresh: max-age, with the stale windows every result has (RFC 5861); no-cache if not fresh at all.
    shortest = min(outcome.fresh_seconds_left or 0 for outcome in outcomes)
    if shortest < _FRESH_ENOUGH:
        fresh = CacheControl.NO_CACHE.value
    else:
        windows = (
            (CacheControl.STALE_WHILE_REVALIDATE, min(outcome.stale_while_revalidate_seconds for outcome in outcomes)),
            (CacheControl.STALE_IF_ERROR, min(outcome.stale_if_error_seconds for outcome in outcomes)),
        )
        fresh = ", ".join(
            [
                f"{CacheControl.MAX_AGE}={int(shortest)}",
                *(f"{name}={int(seconds)}" for name, seconds in windows if seconds >= _FRESH_ENOUGH),
            ]
        )

    # Its tags: a shared cache keeps the response only if a purge could reach every tag of it.
    tags = sorted({tag for outcome in outcomes for tag in outcome.tags})
    tag_header = header_policy.tag_header
    separator = "," if tag_header in {TagHeader.CACHE_TAG, TagHeader.EDGE_CACHE_TAG} else " "
    named = tag_header is None or (
        all(is_plain_tag(tag, separator=separator) for tag in tags)
        and sum(len(tag) + 1 for tag in tags) <= HEADER_BYTES
    )
    shared = named and not personal

    # Who keeps it: the client alone, every shared cache, or a CDN by its own header while the client asks each time.
    added: Headers = []
    if not has_cache_control:
        sharing = header_policy.sharing
        match sharing:
            case Sharing.PRIVATE | Sharing.PUBLIC:
                who = sharing.value if shared else Sharing.PRIVATE.value
                added.append((Header.CACHE_CONTROL.value, f"{who}, {fresh}"))
            case Sharing.CDN | Sharing.SURROGATE:
                header = Header.CDN_CACHE_CONTROL if sharing is Sharing.CDN else Header.SURROGATE_CONTROL
                added.append((Header.CACHE_CONTROL.value, CacheControl.NO_CACHE.value))
                added.append((header.value, fresh if shared else CacheControl.NO_STORE.value))
            case _:
                assert_never(sharing)
    if tag_header is not None and tags and named:
        added.append((tag_header.value, separator.join(tags)))

    # Cache-Status (RFC 9211): hit unless a call missed, by the request when it asked past the cache, and the TTL.
    forwarded = _MISS if any(outcome.status is CacheStatus.MISS for outcome in outcomes) else _HIT
    status = [_CACHE_NAME, _BY_REQUEST if no_cache_asked else forwarded]
    if all(outcome.fresh_seconds_left is not None for outcome in outcomes):
        status.append(f"ttl={int(shortest)}")
    added.append((Header.CACHE_STATUS.value, "; ".join(status)))
    return added
