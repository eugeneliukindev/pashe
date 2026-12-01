"""Fastly: the copies of responses it keeps, purged by their surrogate keys."""

from __future__ import annotations

from http import HTTPStatus
from typing import TYPE_CHECKING, Final, final
from urllib.parse import quote

from pashe._internal.checks import validate_type
from pashe.contrib.cdn import HttpRequest, PurgeError
from pashe.contrib.cdn._purger import BaseAsyncPurger, BasePurger
from pashe.contrib.cdn._tags import parse_purge_tags

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe.contrib.cdn import AsyncSend, HttpResponse, Send

__all__ = ["AsyncFastlyService", "FastlyService"]

_TAGS_PER_REQUEST: Final = 256
_TAG_BYTES: Final = 1024
_HEADER_BYTES: Final = 16_000  # Fastly drops the keys of a Surrogate-Key past 16 KB, with no error


@final
class FastlyService(BasePurger):
    """A service of Fastly, whose copies of responses are purged by their surrogate keys.

    The keys are the tags of ``Surrogate-Key``, which CacheHeadersMiddleware writes with
    ``tag_header=TagHeader.SURROGATE_KEY``: 1 to 1024 printable ASCII characters each, with no
    space. A request takes 256 tags, or 16 KB of them.

    Examples:
        >>> from pashe.contrib.cdn import HttpRequest, HttpResponse
        >>> from pashe.contrib.cdn.fastly import FastlyService
        >>> def send(request: HttpRequest) -> HttpResponse:  # your HTTP client
        ...     return HttpResponse(status=200, body=b"{}")
        >>> service = FastlyService(send, service_id="SU1Z0isxPaozGVKXdv0eY", token="a token")
        >>> service.purge_tags("product:1")
    """

    __slots__ = ()

    def __init__(
        self,
        send: Send,
        /,
        *,
        service_id: str,
        token: str,
        key_secret: str | bytes | None = None,
    ) -> None:
        """Create the service.

        Args:
            send: how to send a request: a function over your HTTP client.
            service_id: the id of the service.
            token: an API token that may purge by key.
            key_secret: the secret of ``{name:hmac}`` in the templates of purges, the one of the cache.

        Raises:
            TypeError: an argument is not of the type its annotation names, or send is async.
            InvalidOptionsError: key_secret is shorter than 16 bytes.
        """
        super().__init__(send, _Api(service_id, token), key_secret=key_secret)


@final
class AsyncFastlyService(BaseAsyncPurger):
    """A service of Fastly, whose copies of responses are purged by their surrogate keys, from async code.

    The keys are the tags of ``Surrogate-Key``, which CacheHeadersMiddleware writes with
    ``tag_header=TagHeader.SURROGATE_KEY``: 1 to 1024 printable ASCII characters each, with no
    space. A request takes 256 tags, or 16 KB of them.

    Examples:
        >>> import asyncio
        >>> from pashe.contrib.cdn import HttpRequest, HttpResponse
        >>> from pashe.contrib.cdn.fastly import AsyncFastlyService
        >>> async def send(request: HttpRequest) -> HttpResponse:  # your HTTP client
        ...     return HttpResponse(status=200, body=b"{}")
        >>> service = AsyncFastlyService(send, service_id="SU1Z0isxPaozGVKXdv0eY", token="a token")
        >>> asyncio.run(service.purge_tags("product:1"))
    """

    __slots__ = ()

    def __init__(
        self,
        send: AsyncSend,
        /,
        *,
        service_id: str,
        token: str,
        key_secret: str | bytes | None = None,
    ) -> None:
        """Create the service.

        Args:
            send: how to send a request: an async function over your HTTP client.
            service_id: the id of the service.
            token: an API token that may purge by key.
            key_secret: the secret of ``{name:hmac}`` in the templates of purges, the one of the cache.

        Raises:
            TypeError: an argument is not of the type its annotation names, or send is not async.
            InvalidOptionsError: key_secret is shorter than 16 bytes.
        """
        super().__init__(send, _Api(service_id, token), key_secret=key_secret)


@final
class _Api:
    __slots__ = ("_token", "_url")

    def __init__(self, service_id: str, token: str) -> None:
        validate_type("service_id", service_id, str)
        validate_type("token", token, str)

        self._url = f"https://api.fastly.com/service/{quote(service_id, safe='')}/purge"
        self._token = token

    def requests(self, tags: Sequence[str]) -> list[HttpRequest]:
        batches: list[str] = []
        batch = ""
        taken = 0
        for tag in parse_purge_tags(tags, separator=" ", max_bytes=_TAG_BYTES):
            longer = f"{batch} {tag}"
            if taken in {0, _TAGS_PER_REQUEST} or len(longer) > _HEADER_BYTES:
                batches.append(tag)
                taken = 1
            else:
                batches[-1] = longer
                taken += 1
            batch = batches[-1]
        return [
            HttpRequest(
                method="POST",
                url=self._url,
                headers={"Fastly-Key": self._token, "Surrogate-Key": keys, "Accept": "application/json"},
                body=b"",
            )
            for keys in batches
        ]

    def check(self, response: HttpResponse) -> None:
        if not HTTPStatus.OK <= response.status < HTTPStatus.MULTIPLE_CHOICES:
            reason = f"Fastly answered {response.status}"
            raise PurgeError(reason, response.status)
