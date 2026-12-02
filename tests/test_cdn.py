"""The purgers of CDNs: what they ask to purge, and how they take the answer."""

from __future__ import annotations

import contextlib
import functools
import json
import pickle
from typing import TYPE_CHECKING, Any, Final

import pytest

from pashe.cdn import AsyncPurger, Cloudflare, Fastly, HTTPResponse, Purger
from pashe.errors import InvalidOptionsError, PurgeError
from tests.harness.helpers import call

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.cdn import HTTPRequest
    from tests.harness.helpers import Side

_PURGED: Final = HTTPResponse(status=200, body=b'{"success": true}')


@pytest.fixture
def client() -> _Client:
    return _Client()


def _zone(side: Side, client: _Client, **options: Any) -> Any:
    purger: Any = AsyncPurger if side.is_async else Purger
    return purger(side.function(client.send), Cloudflare(zone_id="zone/1", token="secret"), **options)


def _service(side: Side, client: _Client) -> Any:
    purger: Any = AsyncPurger if side.is_async else Purger
    return purger(side.function(client.send), Fastly(service_id="service/1", token="secret"))


# The requests


async def test_cloudflare_is_asked_for_the_tags_once_each(side: Side, client: _Client) -> None:
    await call(_zone(side, client).purge_tags, "product:1", "products", "product:1")

    (request,) = client.requests
    assert (request.method, request.url) == (
        "POST",
        "https://api.cloudflare.com/client/v4/zones/zone%2F1/purge_cache",
    )
    assert request.headers == {"Authorization": "Bearer secret", "Content-Type": "application/json"}
    assert client.cloudflare_tags == [["product:1", "products"]]


async def test_fastly_is_asked_for_the_tags_once_each(side: Side, client: _Client) -> None:
    await call(_service(side, client).purge_tags, "product:1", "products", "product:1")

    (request,) = client.requests
    assert (request.method, request.url) == ("POST", "https://api.fastly.com/service/service%2F1/purge")
    assert request.headers["Fastly-Key"] == "secret"
    assert client.fastly_keys == [["product:1", "products"]]


async def test_cloudflare_gets_a_hundred_tags_a_request(side: Side, client: _Client) -> None:
    tags = [f"product:{number}" for number in range(201)]

    await call(_zone(side, client).purge_tags, *tags)

    assert client.cloudflare_tags == [tags[:100], tags[100:200], tags[200:]]


async def test_fastly_gets_256_tags_a_request(side: Side, client: _Client) -> None:
    tags = [f"product:{number}" for number in range(513)]

    await call(_service(side, client).purge_tags, *tags)

    assert client.fastly_keys == [tags[:256], tags[256:512], tags[512:]]


@pytest.mark.parametrize("adapter", [_zone, _service])
async def test_no_tags_is_no_request(side: Side, client: _Client, adapter: Callable[..., Any]) -> None:
    await call(adapter(side, client).purge_tags)

    assert client.requests == []


@pytest.mark.parametrize("tag", ["", "a b", "a\n", "\u044f", "x" * 1025])
@pytest.mark.parametrize("adapter", [_zone, _service])
async def test_a_tag_no_cdn_could_tell_is_refused_before_anything_is_sent(
    side: Side,
    client: _Client,
    adapter: Callable[..., Any],
    tag: str,
) -> None:
    with pytest.raises(InvalidOptionsError, match="cannot be purged"):
        await call(adapter(side, client).purge_tags, "product:1", tag)

    assert client.requests == []


async def test_a_comma_parts_the_tags_of_cloudflare_alone(side: Side, client: _Client) -> None:
    await call(_service(side, client).purge_tags, "a,b")

    with pytest.raises(InvalidOptionsError, match="cannot be purged"):
        await call(_zone(side, client).purge_tags, "a,b")


def test_a_request_shows_no_token() -> None:
    client = _Client()
    Purger(client.send, Cloudflare(zone_id="1", token="secret")).purge_tags("product:1")

    assert "secret" not in repr(client.requests[0])


# The answers


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (403, b'{"success": false, "errors": [{"code": 10000}]}', "Cloudflare answered 403: [{'code': 10000}]"),
        (200, b'{"success": false, "errors": []}', "Cloudflare answered 200"),
        (200, b"[]", "Cloudflare answered 200"),
        (502, b"<html>", "Cloudflare answered 502"),
        (502, b"\xff", "Cloudflare answered 502"),
    ],
)
async def test_cloudflare_purged_only_if_its_answer_says_so(
    side: Side,
    client: _Client,
    status: int,
    body: bytes,
    message: str,
) -> None:
    client.response = HTTPResponse(status=status, body=body)

    with pytest.raises(PurgeError) as caught:
        await call(_zone(side, client).purge_tags, "product:1")

    assert (caught.value.status, str(caught.value)) == (status, f"not purged: {message}")


@pytest.mark.parametrize(("status", "purged"), [(200, True), (202, True), (302, False), (429, False), (520, False)])
async def test_fastly_purged_by_its_status(
    side: Side,
    client: _Client,
    status: int,
    *,
    purged: bool,
) -> None:
    client.response = HTTPResponse(status=status, body=b"")

    with contextlib.nullcontext() if purged else pytest.raises(PurgeError, match=f"Fastly answered {status}"):
        await call(_service(side, client).purge_tags, "product:1")

    assert len(client.requests) == 1


def test_a_purge_error_keeps_its_fields_through_pickle() -> None:
    error = PurgeError("no answer", 429)

    copied: PurgeError = pickle.loads(pickle.dumps(error))  # noqa: S301 - our own bytes

    assert (copied.reason, copied.status, str(copied)) == ("no answer", 429, "not purged: no answer")


# The decorator


@pytest.mark.parametrize("error", [None, ValueError("no such product")], ids=["returns", "raises"])
async def test_a_write_purges_its_tags_after_it_ran(side: Side, client: _Client, error: Exception | None) -> None:
    sent_before_the_write: list[int] = []

    def rename(product_id: int, name: str) -> str:  # noqa: ARG001 - the tag names it
        sent_before_the_write.append(len(client.requests))
        if error is not None:
            raise error
        return name

    purges = _zone(side, client).purges(tags=["products", "product:{product_id}"])

    with contextlib.nullcontext() if error is None else pytest.raises(ValueError, match="no such product"):
        assert await call(purges(side.function(rename)), 1, name="Kettle") == "Kettle"

    assert sent_before_the_write == [0]
    assert client.cloudflare_tags == [["products", "product:1"]]


async def test_a_purge_that_failed_reaches_the_caller_of_the_write(side: Side, client: _Client) -> None:
    written: list[int] = []
    client.response = HTTPResponse(status=429, body=b"")

    def write(product_id: int) -> None:
        written.append(product_id)

    purged = _zone(side, client).purges(tags=["product:{product_id}"])(side.function(write))

    with pytest.raises(PurgeError, match="429"):
        await call(purged, 1)

    assert written == [1]


async def test_a_write_that_raised_keeps_its_error_when_the_purge_fails_too(side: Side, client: _Client) -> None:
    client.response = HTTPResponse(status=429, body=b"")

    def write(product_id: int) -> None:  # noqa: ARG001 - the tag names it
        msg = "no such product"
        raise ValueError(msg)

    purged = _zone(side, client).purges(tags=["product:{product_id}"])(side.function(write))

    with pytest.raises(ValueError, match="no such product") as raised:
        await call(purged, 1)

    [note] = raised.value.__notes__
    assert note.startswith("the purge after it failed too: PurgeError(")


async def test_a_tag_that_cannot_be_purged_is_told_before_the_write(side: Side, client: _Client) -> None:
    written: list[str] = []

    def write(name: str) -> None:
        written.append(name)

    purged = _zone(side, client).purges(tags=["product:{name}"])(side.function(write))

    with pytest.raises(InvalidOptionsError, match="cannot be purged"):
        await call(purged, "a kettle")

    assert (written, client.requests) == ([], [])


def test_a_template_that_names_no_parameter_is_refused_as_the_function_is_decorated(
    side: Side, client: _Client
) -> None:
    purges = _zone(side, client).purges(tags=["product:{product_id}"])

    with pytest.raises(InvalidOptionsError, match="has no such parameter"):
        purges(side.function(lambda name: name))


async def test_a_tag_with_hmac_needs_the_secret_of_the_cache(side: Side, client: _Client) -> None:
    secret = "a secret of 16 bytes or more"
    tag = "user:{email:hmac}"
    filled = side.new_cache(side.memory(), hmac_key=secret).format(tag, email="ada@example.com")

    with pytest.raises(InvalidOptionsError, match="hmac_key"):
        _zone(side, client).purges(tags=[tag])
    await call(
        _zone(side, client, hmac_key=secret).purges(tags=[tag])(side.function(lambda email: email)), "ada@example.com"
    )

    assert client.cloudflare_tags == [[filled]]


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
