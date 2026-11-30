"""CDNs: the copies of responses they keep, purged by their tags; no extra is needed.

An adapter of a CDN, such as pashe.contrib.cdn.cloudflare, makes a request and reads its response.
How it is sent is a function you give it, over httpx, aiohttp, requests or any other client.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import final, override

from pashe.errors import PasheError

__all__ = ["AsyncSend", "HttpRequest", "HttpResponse", "PurgeError", "Send"]


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class HttpRequest:
    """A request an adapter of a CDN wants sent.

    Attributes:
        method: such as ``"POST"``.
        url: the whole URL.
        headers: the headers; the token of the CDN is among them, so the repr leaves them out.
        body: the body, empty when there is none.

    Examples:
        >>> from pashe.contrib.cdn import HttpRequest
        >>> HttpRequest(method="POST", url="https://api.example.com/purge", headers={"Token": "secret"}, body=b"")
        HttpRequest(method='POST', url='https://api.example.com/purge', body=b'')
    """

    method: str
    url: str
    headers: Mapping[str, str] = field(repr=False)
    body: bytes


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class HttpResponse:
    """The response to a request of an adapter.

    Attributes:
        status: the status code.
        body: the body.

    Examples:
        >>> from pashe.contrib.cdn import HttpResponse
        >>> HttpResponse(status=200, body=b"{}").status
        200
    """

    status: int
    body: bytes


type Send = Callable[[HttpRequest], HttpResponse]
"""Sends a request and gives its response, whatever its status.

It raises PurgeError when none came, such as of a timeout: it alone knows the errors of its client.
"""

type AsyncSend = Callable[[HttpRequest], Awaitable[HttpResponse]]
"""As Send, awaited."""


@final
class PurgeError(PasheError):
    """A CDN did not purge: it refused, or no answer came; its copies stay until their TTL ends.

    Attributes:
        reason: why, such as ``"the CDN answered 403"``.
        status: the status of its answer, such as 429 when there were too many requests; None when
            none came.

    Examples:
        >>> from pashe.contrib.cdn import PurgeError
        >>> print(PurgeError("the CDN answered 429", 429))
        not purged: the CDN answered 429
    """

    reason: str
    status: int | None

    def __init__(self, reason: str, status: int | None = None) -> None:
        """Create the error.

        Args:
            reason: why it did not purge.
            status: the status of its answer, None when none came.
        """
        super().__init__(reason, status)

        self.reason = reason
        self.status = status

    @override
    def __str__(self) -> str:
        return f"not purged: {self.reason}"
