"""The purgers of CDNs: what they ask to purge, and how they take the answer."""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Any

import pytest

from pashe.cdn import AsyncPurger, Cloudflare, Fastly, HTTPRequest, HTTPResponse
from pashe.errors import InvalidOptionsError, PurgeError
from tests.unit.web.test_cdn import _Client

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.harness.helpers import NewAsyncCache


@pytest.fixture
def client() -> _Client:
    return _Client()


def _zone(client: _Client, **options: Any) -> AsyncPurger:
    async def send(request: HTTPRequest) -> HTTPResponse:
        return client.send(request)

    return AsyncPurger(send, Cloudflare(zone_id="zone/1", token="secret"), **options)


def _service(client: _Client) -> AsyncPurger:
    async def send(request: HTTPRequest) -> HTTPResponse:
        return client.send(request)

    return AsyncPurger(send, Fastly(service_id="service/1", token="secret"))


# The requests


async def test_cloudflare_is_asked_for_the_tags_once_each(client: _Client) -> None:
    await _zone(client).purge_tags("product:1", "products", "product:1")

    (request,) = client.requests
    assert (request.method, request.url) == (
        "POST",
        "https://api.cloudflare.com/client/v4/zones/zone%2F1/purge_cache",
    )
    assert request.headers == {"Authorization": "Bearer secret", "Content-Type": "application/json"}
    assert client.cloudflare_tags == [["product:1", "products"]]


async def test_fastly_is_asked_for_the_tags_once_each(client: _Client) -> None:
    await _service(client).purge_tags("product:1", "products", "product:1")

    (request,) = client.requests
    assert (request.method, request.url) == ("POST", "https://api.fastly.com/service/service%2F1/purge")
    assert request.headers["Fastly-Key"] == "secret"
    assert client.fastly_keys == [["product:1", "products"]]


async def test_cloudflare_gets_a_hundred_tags_a_request(client: _Client) -> None:
    tags = [f"product:{number}" for number in range(201)]

    await _zone(client).purge_tags(*tags)

    assert client.cloudflare_tags == [tags[:100], tags[100:200], tags[200:]]


async def test_fastly_gets_256_tags_a_request(client: _Client) -> None:
    tags = [f"product:{number}" for number in range(513)]

    await _service(client).purge_tags(*tags)

    assert client.fastly_keys == [tags[:256], tags[256:512], tags[512:]]


@pytest.mark.parametrize(
    "adapter",
    [
        pytest.param(_zone, id="cloudflare"),
        pytest.param(_service, id="fastly"),
    ],
)
async def test_no_tags_is_no_request(client: _Client, adapter: Callable[[_Client], AsyncPurger]) -> None:
    await adapter(client).purge_tags()

    assert client.requests == []


@pytest.mark.parametrize(
    "tag",
    [
        pytest.param("", id="empty"),
        pytest.param("a b", id="with-a-space"),
        pytest.param("a\n", id="with-a-line-break"),
        pytest.param("\u044f", id="not-ascii"),
        pytest.param("x" * 1025, id="longer-than-1024-characters"),
    ],
)
@pytest.mark.parametrize(
    "adapter",
    [
        pytest.param(_zone, id="cloudflare"),
        pytest.param(_service, id="fastly"),
    ],
)
async def test_a_tag_no_cdn_could_tell_is_refused_before_anything_is_sent(
    client: _Client,
    adapter: Callable[[_Client], AsyncPurger],
    tag: str,
) -> None:
    with pytest.raises(InvalidOptionsError, match="cannot be purged"):
        await adapter(client).purge_tags("product:1", tag)

    assert client.requests == []


async def test_a_comma_parts_the_tags_of_cloudflare_alone(client: _Client) -> None:
    await _service(client).purge_tags("a,b")

    with pytest.raises(InvalidOptionsError, match="cannot be purged"):
        await _zone(client).purge_tags("a,b")


# The answers


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        pytest.param(
            403,
            b'{"success": false, "errors": [{"code": 10000}]}',
            "Cloudflare answered 403: [{'code': 10000}]",
            id="refusal-with-its-errors",
        ),
        pytest.param(
            200, b'{"success": false, "errors": []}', "Cloudflare answered 200", id="ok-status-without-success"
        ),
        pytest.param(200, b"[]", "Cloudflare answered 200", id="ok-status-with-a-body-of-another-shape"),
        pytest.param(502, b"<html>", "Cloudflare answered 502", id="outage-with-a-body-not-json"),
        pytest.param(502, b"\xff", "Cloudflare answered 502", id="outage-with-a-body-not-text"),
    ],
)
async def test_cloudflare_purged_only_if_its_answer_says_so(
    client: _Client,
    status: int,
    body: bytes,
    message: str,
) -> None:
    client.response = HTTPResponse(status=status, body=body)

    with pytest.raises(PurgeError) as caught:
        await _zone(client).purge_tags("product:1")

    assert (caught.value.status, str(caught.value)) == (status, f"not purged: {message}")


@pytest.mark.parametrize(
    ("status", "purged"),
    [
        pytest.param(200, True, id="ok-purges"),
        pytest.param(202, True, id="accepted-purges"),
        pytest.param(302, False, id="redirect-fails"),
        pytest.param(429, False, id="too-many-requests-fails"),
        pytest.param(520, False, id="outage-fails"),
    ],
)
async def test_fastly_purged_by_its_status(
    client: _Client,
    status: int,
    *,
    purged: bool,
) -> None:
    client.response = HTTPResponse(status=status, body=b"")

    with contextlib.nullcontext() if purged else pytest.raises(PurgeError, match=f"Fastly answered {status}"):
        await _service(client).purge_tags("product:1")

    assert len(client.requests) == 1


# The decorator


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(None, id="write-returns"),
        pytest.param(ValueError("no such product"), id="write-raises"),
    ],
)
async def test_a_write_purges_its_tags_after_it_ran(client: _Client, error: Exception | None) -> None:
    sent_before_the_write: list[int] = []

    async def rename(product_id: int, name: str) -> str:  # noqa: ARG001 - the tag names it
        sent_before_the_write.append(len(client.requests))
        if error is not None:
            raise error
        return name

    purges = _zone(client).purges(tags=["products", "product:{product_id}"])

    with contextlib.nullcontext() if error is None else pytest.raises(ValueError, match="no such product"):
        assert await purges(rename)(1, name="Kettle") == "Kettle"

    assert sent_before_the_write == [0]
    assert client.cloudflare_tags == [["products", "product:1"]]


async def test_a_purge_that_failed_reaches_the_caller_of_the_write(client: _Client) -> None:
    written: list[int] = []
    client.response = HTTPResponse(status=429, body=b"")

    async def write(product_id: int) -> None:
        written.append(product_id)

    purged = _zone(client).purges(tags=["product:{product_id}"])(write)

    with pytest.raises(PurgeError, match="429"):
        await purged(1)

    assert written == [1]


async def test_a_write_that_raised_keeps_its_error_when_the_purge_fails_too(client: _Client) -> None:
    client.response = HTTPResponse(status=429, body=b"")

    async def write(product_id: int) -> None:  # noqa: ARG001 - the tag names it
        msg = "no such product"
        raise ValueError(msg)

    purged = _zone(client).purges(tags=["product:{product_id}"])(write)

    with pytest.raises(ValueError, match="no such product") as raised:
        await purged(1)

    [note] = raised.value.__notes__
    assert note.startswith("the purge after it failed too: PurgeError(")


async def test_a_tag_that_cannot_be_purged_is_told_before_the_write(client: _Client) -> None:
    written: list[str] = []

    async def write(name: str) -> None:
        written.append(name)

    purged = _zone(client).purges(tags=["product:{name}"])(write)

    with pytest.raises(InvalidOptionsError, match="cannot be purged"):
        await purged("a kettle")

    assert (written, client.requests) == ([], [])


def test_a_template_that_names_no_parameter_is_refused_as_the_function_is_decorated(client: _Client) -> None:
    purges = _zone(client).purges(tags=["product:{product_id}"])

    async def rename(name: str) -> str:
        return name

    with pytest.raises(InvalidOptionsError, match="has no such parameter"):
        purges(rename)


async def test_a_tag_with_hmac_needs_the_secret_of_the_cache(client: _Client, new_async_cache: NewAsyncCache) -> None:
    secret = "a secret of 16 bytes or more"
    tag = "user:{email:hmac}"
    filled = new_async_cache(hmac_key=secret).format(tag, email="ada@example.com")

    async def find(email: str) -> str:
        return email

    with pytest.raises(InvalidOptionsError, match="hmac_key"):
        _zone(client).purges(tags=[tag])
    await _zone(client, hmac_key=secret).purges(tags=[tag])(find)("ada@example.com")

    assert client.cloudflare_tags == [[filled]]
