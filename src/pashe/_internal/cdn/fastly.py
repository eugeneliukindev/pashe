"""Fastly: the copies of responses a service keeps, purged by their surrogate keys."""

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

_KEYS_PER_REQUEST: Final = 256


@final
class Fastly(PurgeAPI):
    """A service of Fastly, whose copies of responses are purged by their surrogate keys: give it to a Purger.

    The keys are the tags of ``Surrogate-Key``, which CacheHeadersMiddleware writes with
    ``tag_header=TagHeader.SURROGATE_KEY``: 1 to 1024 printable ASCII characters each, with no
    space. A request takes 256 keys.

    Examples:
        >>> from pashe.cdn import Fastly, HTTPRequest, HTTPResponse, Purger
        >>> def send(request: HTTPRequest) -> HTTPResponse:  # your HTTP client
        ...     return HTTPResponse(status=200, body=b"{}")
        >>> purger = Purger(send, Fastly(service_id="SU1Z0isxPaozGVKXdv0eY", token="a token"))
        >>> purger.purge_tags("product:1")
    """

    __slots__ = ("_headers", "_url")

    def __init__(self, *, service_id: str, token: str) -> None:
        """Name the service.

        Args:
            service_id: the id of the service.
            token: an API token that may purge by key.
        """
        self._url = f"https://api.fastly.com/service/{quote(service_id, safe='')}/purge"
        self._headers = {"Fastly-Key": token, "Content-Type": "application/json", "Accept": "application/json"}

    @override
    def requests(self, tags: Sequence[str], /) -> list[HTTPRequest]:
        parsed = parse_purge_tags(tags, separator=TagHeader.SURROGATE_KEY.separator)
        return [
            HTTPRequest(
                method="POST", url=self._url, headers=self._headers, body=json.dumps({"surrogate_keys": batch}).encode()
            )
            for batch in itertools.batched(parsed, _KEYS_PER_REQUEST)
        ]

    @override
    def validate(self, response: HTTPResponse, /) -> None:
        if not HTTPStatus.OK <= response.status < HTTPStatus.MULTIPLE_CHOICES:
            reason = f"Fastly answered {response.status}"
            raise PurgeError(reason, response.status)
