from __future__ import annotations

import functools
from typing import TYPE_CHECKING, final

from pashe._internal.keys.templates import Templates
from pashe._internal.side_async import validate_async

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence

    from pashe._internal.cdn.http import AsyncSend, HTTPRequest, PurgeAPI
    from pashe._internal.side_async import AsyncDecorator
    from pashe.options import Tags


@final
class AsyncPurger:
    """Purges the copies a CDN keeps, by their tags: send carries the requests its API makes.

    Examples:
        >>> from pashe.cdn import AsyncPurger, Cloudflare, HTTPRequest, HTTPResponse
        >>> async def send(request: HTTPRequest) -> HTTPResponse:  # your HTTP client
        ...     return HTTPResponse(status=200, body=b'{"success": true}')
        >>> purger = AsyncPurger(send, Cloudflare(zone_id="023e105f4ecef8ad", token="a token"))
        >>> await purger.purge_tags("product:1")
    """

    __slots__ = ("_api", "_send", "_templates")

    def __init__(
        self,
        send: AsyncSend,
        api: PurgeAPI,
        /,
        *,
        hmac_key: str | bytes | None = None,
    ) -> None:
        """Create the purger.

        Args:
            send: how to send a request: a function of the side of the purger, over your HTTP client.
            api: the CDN, such as Cloudflare or Fastly.
            hmac_key: the secret of ``{name:hmac}`` in the templates of purges, the one of the cache.

        Raises:
            TypeError: an argument is not of the type its annotation names, or send is of the other side.
            InvalidOptionsError: hmac_key is shorter than 16 bytes.
        """
        validate_async(send, "give", self)

        self._send = send
        self._api = api
        self._templates = Templates(hmac_key, owner=type(self).__name__)

    async def purge_tags(self, *tags: str) -> None:
        """Ask the CDN to drop every copy that carries one of tags; no tags is no request.

        Call it after the tags are invalidated in the cache: before, the CDN may fetch the old
        response again and keep it.

        Args:
            *tags: the tags, as ``cache.invalidate_tags`` takes them.

        Raises:
            TypeError: a tag is not a str.
            InvalidOptionsError: the CDN cannot purge a tag, such as one with a space: nothing is sent.
            PurgeError: the CDN refused, or send reached nothing. Some of the tags may be purged;
                purging them again does no harm.
        """
        await self._purge(self._api.requests(tags))

    def purges(self, *, tags: Tags) -> AsyncDecorator:
        """Purge tags after every call of a function that writes, as purge_tags would.

        The tags are filled from the arguments of each call, as those of ``@cache.invalidates``,
        and purged whether the call returns or raises: a write that raised may have changed data
        all the same. Put it above ``@cache.invalidates``, so the cache drops the tags first.

        Args:
            tags: templates such as ``["product:{product_id}"]``, as ``@cache.invalidates`` takes
                them; a list or a tuple.

        Returns:
            A decorator for a function of the side of the purger; it raises InvalidOptionsError for a
            template that names no parameter of the function. A call raises InvalidOptionsError for
            a tag the CDN cannot purge, before the function runs, and PurgeError when the purge
            failed, after it; when the function raised, its error goes on, with that of the purge
            in its notes.

        Raises:
            TypeError: tags is not a list or a tuple of str.
            InvalidOptionsError: a template is not one the cache takes.
        """
        tag_templates = self._templates.parse_tags(tags)

        def decorator[**P, R](function: Callable[P, Awaitable[R]], /) -> Callable[P, Awaitable[R]]:
            validate_async(function, "decorate", self)
            keys = self._templates.call_tags(function, tag_templates)

            @functools.wraps(function)
            async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                # before the write: a tag that cannot be purged is told while nothing has changed
                requests = self._api.requests(keys.tags(args, kwargs))
                try:
                    written = await function(*args, **kwargs)
                except BaseException as error:
                    # a write that raised may have changed data all the same; its error is what the caller handles
                    try:  # noqa: WPS505 - the purge after a failed write, whose error goes on with the purge's as a note
                        await self._purge(requests)  # noqa: WPS220 - as above, inside the wrapper of a decorator
                    except Exception as purge_error:  # noqa: BLE001 - not dropped: told on the error of the write
                        error.add_note(f"the purge after it failed too: {purge_error!r}")  # noqa: WPS220 - as above
                    raise
                await self._purge(requests)
                return written

            return wrapper

        return decorator

    async def _purge(self, requests: Sequence[HTTPRequest]) -> None:
        for request in requests:
            self._api.check(await self._send(request))  # noqa: WPS476 - rare: more tags than one request takes
