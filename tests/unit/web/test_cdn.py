"""The purgers of CDNs, apart from their side: what a request shows, what an error keeps, and which send each takes."""

from __future__ import annotations

import functools
import json
import pickle
from typing import TYPE_CHECKING, Final

import pytest

from pashe.cdn import AsyncPurger, Cloudflare, HTTPResponse, Purger
from pashe.errors import PurgeError

if TYPE_CHECKING:
    from pashe.cdn import HTTPRequest

_PURGED: Final = HTTPResponse(status=200, body=b'{"success": true}')


@pytest.fixture
def client() -> _Client:
    return _Client()


def test_a_request_shows_no_token() -> None:
    client = _Client()
    Purger(client.send, Cloudflare(zone_id="1", token="secret")).purge_tags("product:1")

    assert "secret" not in repr(client.requests[0])


def test_a_purge_error_keeps_its_fields_through_pickle() -> None:
    error = PurgeError("no answer", 429)

    copied: PurgeError = pickle.loads(pickle.dumps(error))  # noqa: S301 - our own bytes

    assert (copied.reason, copied.status, str(copied)) == ("no answer", 429, "not purged: no answer")


def test_a_function_of_the_other_side_is_refused() -> None:
    client = _Client()

    async def write() -> None:
        """Change nothing."""

    with pytest.raises(TypeError, match="decorate it with AsyncPurger"):
        Purger(client.send, Cloudflare(zone_id="1", token="secret")).purges(tags=[])(write)


def test_a_send_of_the_other_side_is_refused_as_the_purger_is_made(client: _Client) -> None:
    async def send(request: HTTPRequest) -> HTTPResponse:
        return client.send(request)

    api = Cloudflare(zone_id="1", token="secret")

    with pytest.raises(TypeError, match="is async: give it to AsyncPurger"):
        Purger(send, api)  # type: ignore[arg-type]  # what a type checker would refuse too
    with pytest.raises(TypeError, match="is not async: give it to Purger"):
        AsyncPurger(client.send, api)  # type: ignore[arg-type]  # as above


async def test_an_async_send_may_be_an_object_a_method_or_a_partial(client: _Client) -> None:
    sender = _AsyncCallable(client)

    for send in (sender, sender.send, functools.partial(sender.send)):
        await AsyncPurger(send, Cloudflare(zone_id="1", token="secret")).purge_tags("products")

    assert client.cloudflare_tags == [["products"]] * 3


class _Client:
    """An HTTP client that keeps what was sent and answers as a CDN that takes every purge, unless told otherwise."""

    def __init__(self) -> None:
        self.requests: list[HTTPRequest] = []
        self.response = _PURGED

    @property
    def cloudflare_tags(self) -> list[list[str]]:
        return [json.loads(request.body)["tags"] for request in self.requests]

    @property
    def fastly_keys(self) -> list[list[str]]:
        return [json.loads(request.body)["surrogate_keys"] for request in self.requests]

    def send(self, request: HTTPRequest) -> HTTPResponse:
        self.requests.append(request)
        return self.response


class _AsyncCallable:
    """A sender that keeps state, such as a client, and is called as a function."""

    def __init__(self, client: _Client) -> None:
        self._client = client

    async def __call__(self, request: HTTPRequest) -> HTTPResponse:
        return self._client.send(request)

    async def send(self, request: HTTPRequest) -> HTTPResponse:
        return self._client.send(request)
