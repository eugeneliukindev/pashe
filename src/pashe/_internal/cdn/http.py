"""What a purger and the API of a CDN pass between them: the requests, their answers, and how they are sent."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import final

type Send = Callable[[HTTPRequest], HTTPResponse]
"""Sends a request and gives its response, whatever its status.

It raises PurgeError when none came, such as of a timeout: it alone knows the errors of its client.
"""

type AsyncSend = Callable[[HTTPRequest], Awaitable[HTTPResponse]]
"""As Send, awaited."""


class PurgeAPI(ABC):
    """What one CDN asks of a purge, with no input or output of its own: subclass it for a CDN pashe has none for.

    A purger sends what requests gives, and hands each response to validate.

    Examples:
        >>> from pashe.cdn import HTTPRequest, HTTPResponse, Purger, PurgeAPI
        >>> from pashe.errors import PurgeError
        >>> class Varnish(PurgeAPI):
        ...     def requests(self, tags):
        ...         return [
        ...             HTTPRequest(method="PURGE", url="http://varnish/", headers={"xkey": " ".join(tags)}, body=b"")
        ...         ]
        ...
        ...     def validate(self, response):
        ...         if response.status != 200:
        ...             raise PurgeError(f"Varnish answered {response.status}", response.status)
        >>> purger = Purger(lambda request: HTTPResponse(status=200, body=b""), Varnish())
        >>> purger.purge_tags("product:1")
    """

    __slots__ = ()

    @abstractmethod
    def requests(self, tags: Sequence[str], /) -> Sequence[HTTPRequest]:
        """The requests that purge tags, none for no tags.

        Args:
            tags: the tags, each once.

        Returns:
            The requests, in the order to send them.

        Raises:
            InvalidOptionsError: the CDN cannot purge a tag, such as one with a space.
        """

    @abstractmethod
    def validate(self, response: HTTPResponse, /) -> None:
        """Return if the CDN accepted the request this answers.

        Args:
            response: the answer of the CDN.

        Raises:
            PurgeError: the CDN refused.
        """


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class HTTPRequest:
    """A request the API of a CDN wants sent.

    Attributes:
        method: such as ``"POST"``.
        url: the whole URL.
        headers: the headers; the token of the CDN is among them, so the repr leaves them out.
        body: the body, empty when there is none.

    Examples:
        >>> from pashe.cdn import HTTPRequest
        >>> HTTPRequest(method="POST", url="https://api.example.com/purge", headers={"Token": "secret"}, body=b"")
        HTTPRequest(method='POST', url='https://api.example.com/purge', body=b'')
    """

    method: str
    url: str
    headers: Mapping[str, str] = field(repr=False)
    body: bytes


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class HTTPResponse:
    """The response to a request of the API of a CDN.

    Attributes:
        status: the status code.
        body: the body.

    Examples:
        >>> from pashe.cdn import HTTPResponse
        >>> HTTPResponse(status=200, body=b"{}").status
        200
    """

    status: int
    body: bytes
