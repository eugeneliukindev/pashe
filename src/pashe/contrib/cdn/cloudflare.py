"""Cloudflare: the copies of responses it keeps, purged by their tags."""

from __future__ import annotations

import itertools
import json
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, Final, final
from urllib.parse import quote

from pashe._internal.checks import validate_type
from pashe.contrib.cdn import HttpRequest, PurgeError
from pashe.contrib.cdn._purger import BaseAsyncPurger, BasePurger
from pashe.contrib.cdn._tags import parse_purge_tags

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe.contrib.cdn import AsyncSend, HttpResponse, Send

__all__ = ["AsyncCloudflareZone", "CloudflareZone"]

_TAGS_PER_REQUEST: Final = 100
_TAG_BYTES: Final = 1024


@final
class CloudflareZone(BasePurger):
    """A zone of Cloudflare, whose copies of responses are purged by their tags.

    The tags are those of ``Cache-Tag``, which CacheHeadersMiddleware writes with
    ``tag_header=TagHeader.CACHE_TAG``: 1 to 1024 printable ASCII characters each, with no space
    and no comma. Cloudflare tells no case: ``User:1`` is ``user:1``. A request takes 100 tags; an
    accepted one needs a moment to reach every server of Cloudflare.

    Examples:
        >>> from pashe.contrib.cdn import HttpRequest, HttpResponse
        >>> from pashe.contrib.cdn.cloudflare import CloudflareZone
        >>> def send(request: HttpRequest) -> HttpResponse:  # your HTTP client
        ...     return HttpResponse(status=200, body=b'{"success": true}')
        >>> zone = CloudflareZone(send, zone_id="023e105f4ecef8ad", token="a token")
        >>> zone.purge_tags("product:1")
    """

    __slots__ = ()

    def __init__(
        self,
        send: Send,
        /,
        *,
        zone_id: str,
        token: str,
        key_secret: str | bytes | None = None,
    ) -> None:
        """Create the zone.

        Args:
            send: how to send a request: a function over your HTTP client.
            zone_id: the id of the zone, from its overview in the dashboard.
            token: an API token with the permission Cache Purge.
            key_secret: the secret of ``{name:hmac}`` in the templates of purges, the one of the cache.

        Raises:
            TypeError: an argument is not of the type its annotation names, or send is async.
            InvalidOptionsError: key_secret is shorter than 16 bytes.
        """
        super().__init__(send, _Api(zone_id, token), key_secret=key_secret)


@final
class AsyncCloudflareZone(BaseAsyncPurger):
    """A zone of Cloudflare, whose copies of responses are purged by their tags, from async code.

    The tags are those of ``Cache-Tag``, which CacheHeadersMiddleware writes with
    ``tag_header=TagHeader.CACHE_TAG``: 1 to 1024 printable ASCII characters each, with no space
    and no comma. Cloudflare tells no case: ``User:1`` is ``user:1``. A request takes 100 tags; an
    accepted one needs a moment to reach every server of Cloudflare.

    Examples:
        >>> import asyncio
        >>> from pashe.contrib.cdn import HttpRequest, HttpResponse
        >>> from pashe.contrib.cdn.cloudflare import AsyncCloudflareZone
        >>> async def send(request: HttpRequest) -> HttpResponse:  # your HTTP client
        ...     return HttpResponse(status=200, body=b'{"success": true}')
        >>> zone = AsyncCloudflareZone(send, zone_id="023e105f4ecef8ad", token="a token")
        >>> asyncio.run(zone.purge_tags("product:1"))
    """

    __slots__ = ()

    def __init__(
        self,
        send: AsyncSend,
        /,
        *,
        zone_id: str,
        token: str,
        key_secret: str | bytes | None = None,
    ) -> None:
        """Create the zone.

        Args:
            send: how to send a request: an async function over your HTTP client.
            zone_id: the id of the zone, from its overview in the dashboard.
            token: an API token with the permission Cache Purge.
            key_secret: the secret of ``{name:hmac}`` in the templates of purges, the one of the cache.

        Raises:
            TypeError: an argument is not of the type its annotation names, or send is not async.
            InvalidOptionsError: key_secret is shorter than 16 bytes.
        """
        super().__init__(send, _Api(zone_id, token), key_secret=key_secret)


@final
class _Api:
    __slots__ = ("_headers", "_url")

    def __init__(self, zone_id: str, token: str) -> None:
        validate_type("zone_id", zone_id, str)
        validate_type("token", token, str)

        self._url = f"https://api.cloudflare.com/client/v4/zones/{quote(zone_id, safe='')}/purge_cache"
        self._headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def requests(self, tags: Sequence[str]) -> list[HttpRequest]:
        parsed = parse_purge_tags(tags, separator=",", max_bytes=_TAG_BYTES)
        return [
            HttpRequest(method="POST", url=self._url, headers=self._headers, body=json.dumps({"tags": batch}).encode())
            for batch in itertools.batched(parsed, _TAGS_PER_REQUEST)
        ]

    def check(self, response: HttpResponse) -> None:
        try:
            answer: Any = json.loads(response.body)
        except ValueError:
            # a page of a proxy, not of the API: no success
            answer = None
        match answer:
            case {"success": True} if response.status == HTTPStatus.OK:
                return
            case {"errors": errors} if errors:
                reason = f"Cloudflare answered {response.status}: {errors}"
            case _:
                reason = f"Cloudflare answered {response.status}"
        raise PurgeError(reason, response.status)
