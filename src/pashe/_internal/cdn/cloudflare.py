"""Cloudflare: the copies of responses a zone keeps, purged by their tags."""

from __future__ import annotations

import itertools
import json
from http import HTTPStatus
from typing import TYPE_CHECKING, Final, final, override
from urllib.parse import quote

from pashe._internal.cdn.http import HTTPRequest, PurgeAPI
from pashe._internal.web.headers import TagHeader
from pashe._internal.web.tags import parse_purge_tags
from pashe.errors import PurgeError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe._internal.cdn.http import HTTPResponse

_TAGS_PER_REQUEST: Final = 100


@final
class Cloudflare(PurgeAPI):
    """A zone of Cloudflare, whose copies of responses are purged by their tags: give it to a Purger.

    The tags are those of ``Cache-Tag``, which CacheHeadersMiddleware writes with
    ``tag_header=TagHeader.CACHE_TAG``: 1 to 1024 printable ASCII characters each, with no space
    and no comma. Cloudflare tells no case: ``User:1`` is ``user:1``. A request takes 100 tags; an
    accepted one needs a moment to reach every server of Cloudflare.

    Examples:
        >>> from pashe.cdn import Cloudflare, HTTPRequest, HTTPResponse, Purger
        >>> def send(request: HTTPRequest) -> HTTPResponse:  # your HTTP client
        ...     return HTTPResponse(status=200, body=b'{"success": true}')
        >>> purger = Purger(send, Cloudflare(zone_id="023e105f4ecef8ad", token="a token"))
        >>> purger.purge_tags("product:1")
    """

    __slots__ = ("_headers", "_url")

    def __init__(self, *, zone_id: str, token: str) -> None:
        """Name the zone.

        Args:
            zone_id: the id of the zone, from its overview in the dashboard.
            token: an API token with the permission Cache Purge.
        """
        self._url = f"https://api.cloudflare.com/client/v4/zones/{quote(zone_id, safe='')}/purge_cache"
        self._headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    @override
    def requests(self, tags: Sequence[str], /) -> list[HTTPRequest]:
        parsed = parse_purge_tags(tags, separator=TagHeader.CACHE_TAG.separator)
        return [
            HTTPRequest(method="POST", url=self._url, headers=self._headers, body=json.dumps({"tags": batch}).encode())
            for batch in itertools.batched(parsed, _TAGS_PER_REQUEST)
        ]

    @override
    def validate(self, response: HTTPResponse, /) -> None:
        try:
            answer: object = json.loads(response.body)
        except ValueError:
            # a page of a proxy, not of the API: no success
            answer = None

        match answer:
            case {"success": True} if response.status == HTTPStatus.OK:  # pyrefly: ignore[not-callable]  # a mapping pattern of an object: pyrefly reads it as Never
                return
            case {"errors": object() as errors} if errors:  # pyrefly: ignore[not-callable]  # as above
                reason = f"Cloudflare answered {response.status}: {errors}"
            case _:
                reason = f"Cloudflare answered {response.status}"
        raise PurgeError(reason, response.status)
