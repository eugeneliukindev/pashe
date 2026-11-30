from __future__ import annotations

import enum
import hashlib
import math
from dataclasses import dataclass
from http import HTTPStatus
from typing import TYPE_CHECKING, Final, assert_never, final

from pashe._internal.checks import validate_type
from pashe.hooks import CacheStatus

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from pashe.hooks import Outcome
    from pashe.ratelimit import RateLimitState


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


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class HeaderPolicy:
    # what a middleware was told of the headers of caching it adds
    sharing: Sharing
    tag_header: TagHeader | None


_ETAG_BYTES: Final = 16
_WEAK: Final = "W/"
_ANY: Final = "*"
_FRESH_ENOUGH: Final = 1  # max-age counts whole seconds: a result fresh for less is revalidated
_CACHE_NAME: Final = "pashe"
_HIT: Final = "hit"
_MISS: Final = "fwd=miss"
_BY_REQUEST: Final = "fwd=request"
_MAX_TAG_BYTES: Final = 16_384  # what Fastly and Cloudflare take in one header
_BODY_HEADERS: Final = frozenset((Header.CONTENT_LENGTH, Header.CONTENT_TYPE))  # a 304 has no body they describe


def add_cache_headers(
    status: int,
    headers: Sequence[tuple[str, str]],
    body: bytes,
    *,
    client_etags: frozenset[str],
    outcomes: Sequence[Outcome],
    header_policy: HeaderPolicy,
    refresh: bool,
) -> Response:
    """``status`` is one cacheable took: the transports check it before they hold the body back."""
    present = {name.lower(): value for name, value in headers}
    etag = present.get(Header.ETAG) or _etag(body)
    # .value: a WSGI server, such as wsgiref, takes a name of type str only, not a StrEnum
    full = [*headers, *([] if Header.ETAG in present else [(Header.ETAG.value, etag)])]

    if outcomes:
        full += _freshness(outcomes, header_policy, has_cache_control=Header.CACHE_CONTROL in present, refresh=refresh)

    if has_matching_etag(client_etags, etag):
        return Response(
            status=HTTPStatus.NOT_MODIFIED,
            headers=[(name, value) for name, value in full if name.lower() not in _BODY_HEADERS],
            body=b"",
        )
    return Response(status=status, headers=full, body=body)


def refreshes[R](
    honor_no_cache: Callable[[R], bool] | None,
    request: R,
    *,
    cache_control: str | None,
    pragma: str | None,
) -> bool:
    """Whether a request asks past every stored result, and honor_no_cache lets it.

    Cache-Control: no-cache or the Pragma of HTTP/1.0 asks; max-age=0, which a browser
    sends on a plain refresh, does not.
    """
    if honor_no_cache is None:
        return False
    asked = _directives(cache_control) | _directives(pragma)
    return CacheControl.NO_CACHE in asked and honor_no_cache(request)


def is_cacheable(status: int) -> bool:
    """Only a 200 gets an ETag and the freshness of its results: another status says nothing they describe."""
    return status == HTTPStatus.OK


def parse_header_policy(sharing: object, tag_header: object) -> HeaderPolicy:
    validate_type("sharing", sharing, Sharing)
    validate_type("tag_header", tag_header, TagHeader | None)
    return HeaderPolicy(sharing=sharing, tag_header=tag_header)  # type: ignore[arg-type]  # both just checked


def parse_if_none_match(if_none_match: str | None) -> frozenset[str]:
    """The ETags of If-None-Match, without W/: the weak comparison of RFC 9110 counts none."""
    if if_none_match is None:
        return frozenset()
    return frozenset(name.strip().removeprefix(_WEAK) for name in if_none_match.split(","))


def has_matching_etag(client_etags: frozenset[str], etag: str) -> bool:
    """``client_etags`` as parse_if_none_match gave them."""
    return _ANY in client_etags or etag.removeprefix(_WEAK) in client_etags


def rate_limit_headers(state: RateLimitState) -> dict[str, str]:
    return {
        Header.RATELIMIT_LIMIT.value: str(state.calls),
        Header.RATELIMIT_REMAINING.value: str(state.remaining),
        Header.RATELIMIT_RESET.value: str(math.ceil(state.reset_after_seconds)),
    }


type Headers = list[tuple[str, str]]


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class Response:
    # a response with the headers of caching added, or turned into a 304
    status: int
    headers: Headers
    body: bytes


def _freshness(
    outcomes: Sequence[Outcome],
    header_policy: HeaderPolicy,
    *,
    has_cache_control: bool,
    refresh: bool,
) -> Headers:
    """A response is as fresh as its shortest-lived result; one that was not stored is not fresh.

    A response whose tags its tag header cannot name is kept by no shared cache, which could
    never purge it.
    """
    shortest = min(outcome.fresh_seconds_left or 0 for outcome in outcomes)
    tags = sorted({tag for outcome in outcomes for tag in outcome.tags})
    tag_header = header_policy.tag_header
    named = tag_header is None or _can_name(tags)

    added = [] if has_cache_control else _cache_control(outcomes, header_policy, shortest, named=named)
    if tag_header is not None and tags and named:
        separator = "," if tag_header in {TagHeader.CACHE_TAG, TagHeader.EDGE_CACHE_TAG} else " "
        added.append((tag_header.value, separator.join(tags)))
    added.append((Header.CACHE_STATUS.value, _cache_status(outcomes, shortest, refresh=refresh)))
    return added


def _cache_control(
    outcomes: Sequence[Outcome],
    header_policy: HeaderPolicy,
    shortest: float,
    *,
    named: bool,
) -> Headers:
    """Cache-Control, and the header of a CDN that keeps its freshness from the client."""
    fresh = _fresh_directives(outcomes, shortest)
    sharing = header_policy.sharing
    match sharing:
        case Sharing.PRIVATE | Sharing.PUBLIC:
            who = sharing.value if named else Sharing.PRIVATE.value
            return [(Header.CACHE_CONTROL.value, f"{who}, {fresh}")]
        case Sharing.CDN | Sharing.SURROGATE:
            header = Header.CDN_CACHE_CONTROL if sharing is Sharing.CDN else Header.SURROGATE_CONTROL
            shared = (header.value, fresh if named else CacheControl.NO_STORE.value)
            return [(Header.CACHE_CONTROL.value, CacheControl.NO_CACHE.value), shared]
        case _:
            assert_never(sharing)


def _cache_status(
    outcomes: Sequence[Outcome],
    shortest: float,
    *,
    refresh: bool,
) -> str:
    hit = all(outcome.status is not CacheStatus.MISS for outcome in outcomes)
    forwarded = _HIT if hit else _MISS
    status = [_CACHE_NAME, _BY_REQUEST if refresh else forwarded]
    if all(outcome.fresh_seconds_left is not None for outcome in outcomes):
        status.append(f"ttl={int(shortest)}")
    return "; ".join(status)


def _fresh_directives(outcomes: Sequence[Outcome], shortest: float) -> str:
    """max-age, with the stale windows every result has, as RFC 5861 tells them; no-cache if not fresh."""
    if shortest < _FRESH_ENOUGH:
        return CacheControl.NO_CACHE.value
    directives = [f"{CacheControl.MAX_AGE}={int(shortest)}"]
    windows = (
        (CacheControl.STALE_WHILE_REVALIDATE, min(outcome.stale_while_revalidate_seconds for outcome in outcomes)),
        (CacheControl.STALE_IF_ERROR, min(outcome.stale_if_error_seconds for outcome in outcomes)),
    )
    directives.extend(f"{name}={int(seconds)}" for name, seconds in windows if seconds >= _FRESH_ENOUGH)
    return ", ".join(directives)


def _can_name(tags: Sequence[str]) -> bool:
    """Whether every tag fits a tag header: none holds a space or a comma, which part tags, and all fit its size."""
    plain = all(tag and not any(char.isspace() or char == "," for char in tag) for tag in tags)  # noqa: WPS221 - one rule of a tag
    return plain and sum(len(tag.encode()) + 1 for tag in tags) <= _MAX_TAG_BYTES


def _etag(body: bytes) -> str:
    digest = hashlib.blake2b(body, digest_size=_ETAG_BYTES).hexdigest()
    return f'"{digest}"'


def _directives(value: str | None) -> set[str]:
    """The names of the directives of a header such as Cache-Control, in lower case."""
    return {part.partition("=")[0].strip().lower() for part in (value or "").split(",")}
