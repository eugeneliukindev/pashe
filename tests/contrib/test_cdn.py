"""The adapters of CDNs: what they ask to purge, and how they take the answer."""

from __future__ import annotations

import contextlib
import functools
import json
import pickle
from typing import TYPE_CHECKING, Any, Final

import pytest

from pashe.contrib.cdn import HttpResponse, PurgeError
from pashe.contrib.cdn.cloudflare import AsyncCloudflareZone, CloudflareZone
from pashe.contrib.cdn.fastly import AsyncFastlyService, FastlyService
from pashe.errors import InvalidOptionsError
from tests.harness.helpers import call

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.contrib.cdn import HttpRequest
    from tests.harness.helpers import Side

_PURGED: Final = HttpResponse(status=200, body=b'{"success": true}')


@pytest.fixture
def client() -> _Client:
    return _Client()


def _zone(side: Side, client: _Client, **options: Any) -> Any:
    zone: Any = AsyncCloudflareZone if side.is_async else CloudflareZone
    return zone(side.function(client.send), zone_id="zone/1", token="secret", **options)


def _service(side: Side, client: _Client) -> Any:
    service: Any = AsyncFastlyService if side.is_async else FastlyService
    return service(side.function(client.send), service_id="service/1", token="secret")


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
    assert request.headers["Surrogate-Key"] == "product:1 products"


async def test_cloudflare_gets_a_hundred_tags_a_request(side: Side, client: _Client) -> None:
    tags = [f"product:{number}" for number in range(201)]

    await call(_zone(side, client).purge_tags, *tags)

    assert client.cloudflare_tags == [tags[:100], tags[100:200], tags[200:]]


async def test_fastly_gets_256_tags_a_request(side: Side, client: _Client) -> None:
    tags = [f"product:{number}" for number in range(513)]

    await call(_service(side, client).purge_tags, *tags)

    sent = [request.headers["Surrogate-Key"].split(" ") for request in client.requests]
    assert sent == [tags[:256], tags[256:512], tags[512:]]


async def test_fastly_gets_16_kb_of_tags_a_request(side: Side, client: _Client) -> None:
    tags = [f"{number:02}".ljust(1000, "x") for number in range(20)]

    await call(_service(side, client).purge_tags, *tags)

    sent = [request.headers["Surrogate-Key"] for request in client.requests]
    assert " ".join(sent).split(" ") == tags
    assert [len(keys) <= 16_000 for keys in sent] == [True, True]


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
    CloudflareZone(client.send, zone_id="1", token="secret").purge_tags("product:1")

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
    client.response = HttpResponse(status=status, body=body)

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
    client.response = HttpResponse(status=status, body=b"")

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
    client.response = HttpResponse(status=429, body=b"")

    def write(product_id: int) -> None:
        written.append(product_id)

    purged = _zone(side, client).purges(tags=["product:{product_id}"])(side.function(write))

    with pytest.raises(PurgeError, match="429"):
        await call(purged, 1)

    assert written == [1]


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
    filled = side.new_cache(side.memory(), key_secret=secret).fill(tag, email="ada@example.com")

    with pytest.raises(InvalidOptionsError, match="key_secret"):
        _zone(side, client).purges(tags=[tag])
    await call(
        _zone(side, client, key_secret=secret).purges(tags=[tag])(side.function(lambda email: email)), "ada@example.com"
    )

    assert client.cloudflare_tags == [[filled]]


def test_a_function_of_the_other_side_is_refused() -> None:
    client = _Client()

    async def write() -> None:
        """Change nothing."""

    with pytest.raises(TypeError, match="AsyncCloudflareZone"):
        CloudflareZone(client.send, zone_id="1", token="secret").purges(tags=[])(write)


@pytest.mark.parametrize(
    ("adapter", "twin", "id_name"),
    [
        (CloudflareZone, AsyncCloudflareZone, "zone_id"),
        (FastlyService, AsyncFastlyService, "service_id"),
    ],
)
def test_a_send_of_the_other_side_is_refused_as_the_adapter_is_made(
    adapter: Any,
    twin: Any,
    id_name: str,
    client: _Client,
) -> None:
    async def send(request: HttpRequest) -> HttpResponse:
        return client.send(request)

    options = {id_name: "1", "token": "secret"}

    with pytest.raises(TypeError, match=f"send is async: give it to {twin.__name__}"):
        adapter(send, **options)
    with pytest.raises(TypeError, match=f"send is not async: give it to {adapter.__name__}"):
        twin(client.send, **options)


async def test_an_async_send_may_be_an_object_a_method_or_a_partial(client: _Client) -> None:
    sender = _AsyncCallable(client)

    for send in (sender, sender.send, functools.partial(sender.send)):
        await AsyncCloudflareZone(send, zone_id="1", token="secret").purge_tags("products")

    assert client.cloudflare_tags == [["products"]] * 3


class _Client:
    """An HTTP client that keeps what was sent and answers as a CDN that takes every purge, unless told otherwise."""

    def __init__(self) -> None:
        self.requests: list[HttpRequest] = []
        self.response = _PURGED

    @property
    def cloudflare_tags(self) -> list[list[str]]:
        return [json.loads(request.body)["tags"] for request in self.requests]

    def send(self, request: HttpRequest) -> HttpResponse:
        self.requests.append(request)
        return self.response


class _AsyncCallable:
    """A sender that keeps state, such as a client, and is called as a function."""

    def __init__(self, client: _Client) -> None:
        self._client = client

    async def __call__(self, request: HttpRequest) -> HttpResponse:
        return self._client.send(request)

    async def send(self, request: HttpRequest) -> HttpResponse:
        return self._client.send(request)
