from __future__ import annotations

import functools
from typing import TYPE_CHECKING, Protocol

from pashe._internal.async_.side import validate_async
from pashe._internal.checks import FUNCTION, is_async, validate_type
from pashe._internal.keys.function import KeyFormat
from pashe._internal.sync.side import validate_sync

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence

    from pashe._internal.async_.side import AsyncDecorator
    from pashe._internal.sync.side import Decorator
    from pashe.contrib.cdn import AsyncSend, HttpRequest, HttpResponse, Send
    from pashe.options import Tags


class PurgeApi(Protocol):
    # What one CDN asks of a purge, with no input or output of its own.

    def requests(self, tags: Sequence[str]) -> list[HttpRequest]:
        """The requests that purge tags, none for no tags; a tag the CDN cannot purge raises InvalidOptionsError."""
        ...

    def check(self, response: HttpResponse) -> None:
        """Raise PurgeError unless the CDN accepted the request."""
        ...


class BasePurger:
    """Purges the copies a CDN keeps, by their tags."""

    __slots__ = ("_api", "_key_format", "_send")

    def __init__(
        self,
        send: Send,
        api: PurgeApi,
        *,
        key_secret: str | bytes | None,
    ) -> None:
        """Made by an adapter of a CDN, over the API of it."""
        validate_type("send", send, FUNCTION)
        if is_async(send):
            msg = f"send is async: give it to Async{type(self).__name__}"
            raise TypeError(msg)

        self._send = send
        self._api = api
        self._key_format = KeyFormat(key_secret, owner=type(self).__name__)

    def purge_tags(self, *tags: str) -> None:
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
        self._purge(self._api.requests(tags))

    def purges(self, *, tags: Tags) -> Decorator:
        """Purge tags after every call of a function that writes, as purge_tags would.

        The tags are filled from the arguments of each call, as those of ``@cache.invalidates``,
        and purged whether the call returns or raises: a write that raised may have changed data
        all the same. Put it above ``@cache.invalidates``, so the cache drops the tags first.

        Args:
            tags: templates such as ``["product:{product_id}"]``, as ``@cache.invalidates`` takes
                them; a list or a tuple.

        Returns:
            A decorator for a ``def`` function; it raises InvalidOptionsError for a template that
            names no parameter of the function. A call raises InvalidOptionsError for a tag the CDN
            cannot purge, before the function runs, and PurgeError when the purge failed, after it.

        Raises:
            TypeError: tags is not a list or a tuple of str.
            InvalidOptionsError: a template is not one the cache takes.
        """
        tag_templates = self._key_format.parse_tags(tags)

        def decorator[**P, R](function: Callable[P, R], /) -> Callable[P, R]:
            validate_sync(function, "decorate", self)
            keys = self._key_format.call_tags(function, tag_templates)

            @functools.wraps(function)
            def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                # before the write: a tag that cannot be purged is told while nothing has changed
                requests = self._api.requests(keys.tags(args, kwargs))
                try:
                    return function(*args, **kwargs)
                finally:
                    # a write that raised may have changed data all the same
                    self._purge(requests)

            return wrapper

        return decorator

    def _purge(self, requests: Sequence[HttpRequest]) -> None:
        for request in requests:
            self._api.check(self._send(request))


class BaseAsyncPurger:
    """Purges the copies a CDN keeps, by their tags, from async code."""

    __slots__ = ("_api", "_key_format", "_send")

    def __init__(
        self,
        send: AsyncSend,
        api: PurgeApi,
        *,
        key_secret: str | bytes | None,
    ) -> None:
        """Made by an adapter of a CDN, over the API of it."""
        validate_type("send", send, FUNCTION)
        if not is_async(send):
            twin = type(self).__name__.removeprefix("Async")
            msg = f"send is not async: give it to {twin}"
            raise TypeError(msg)

        self._send = send
        self._api = api
        self._key_format = KeyFormat(key_secret, owner=type(self).__name__)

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
            A decorator for an ``async def`` function; it raises InvalidOptionsError for a template
            that names no parameter of the function. A call raises InvalidOptionsError for a tag the
            CDN cannot purge, before the function runs, and PurgeError when the purge failed, after it.

        Raises:
            TypeError: tags is not a list or a tuple of str.
            InvalidOptionsError: a template is not one the cache takes.
        """
        tag_templates = self._key_format.parse_tags(tags)

        def decorator[**P, R](function: Callable[P, Awaitable[R]], /) -> Callable[P, Awaitable[R]]:
            validate_async(function, "decorate", self)
            keys = self._key_format.call_tags(function, tag_templates)

            @functools.wraps(function)
            async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                # before the write: a tag that cannot be purged is told while nothing has changed
                requests = self._api.requests(keys.tags(args, kwargs))
                try:
                    return await function(*args, **kwargs)
                finally:
                    # a write that raised may have changed data all the same
                    await self._purge(requests)

            return wrapper

        return decorator

    async def _purge(self, requests: Sequence[HttpRequest]) -> None:
        for request in requests:
            self._api.check(await self._send(request))  # noqa: WPS476 - rare: more tags than one request takes
