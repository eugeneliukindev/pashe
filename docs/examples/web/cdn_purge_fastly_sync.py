import json

import httpx

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.cdn import Fastly, HTTPRequest, HTTPResponse, Purger
from pashe.errors import PurgeError

cache = Cache(MemoryBackend())
names = {1: "Kettle"}  # the database of the page
purged: list[list[str]] = []


def fastly(request: httpx.Request) -> httpx.Response:
    purged.append(json.loads(request.content)["surrogate_keys"])  # stands in for Fastly
    return httpx.Response(200, json={"success": True})


client = httpx.Client(timeout=5, transport=httpx.MockTransport(fastly))  # yours has no transport


def send(request: HTTPRequest) -> HTTPResponse:
    try:
        response = client.request(request.method, request.url, headers=dict(request.headers), content=request.body)
    except httpx.TransportError as error:
        reason = "Fastly did not answer"
        raise PurgeError(reason) from error
    return HTTPResponse(status=response.status_code, body=response.content)


purger = Purger(send, Fastly(service_id="your service", token="your token"))


@cache(ttl=600, tags=["products", "product:{product_id}"])
def get_product(product_id: int) -> str:
    return names[product_id]


@purger.purges(tags=["product:{product_id}"])  # then the CDN
@cache.invalidates(tags=["product:{product_id}"])  # first the cache
def rename(product_id: int, name: str) -> None:
    names[product_id] = name


def main() -> None:
    get_product(1)
    rename(1, "Teapot")
    assert get_product(1) == "Teapot"

    purger.purge_tags("products")  # by hand
    assert purged == [["product:1"], ["products"]]
