import json

import httpx

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.cdn import AsyncPurger, Fastly, HTTPRequest, HTTPResponse
from pashe.errors import PurgeError

cache = AsyncCache(AsyncMemoryBackend())
names = {1: "Kettle"}  # the database of the page
purged: list[list[str]] = []


def fastly(request: httpx.Request) -> httpx.Response:
    purged.append(json.loads(request.content)["surrogate_keys"])  # stands in for Fastly
    return httpx.Response(200, json={"success": True})


client = httpx.AsyncClient(timeout=5, transport=httpx.MockTransport(fastly))  # yours has no transport


async def send(request: HTTPRequest) -> HTTPResponse:
    try:
        response = await client.request(
            request.method, request.url, headers=dict(request.headers), content=request.body
        )
    except httpx.TransportError as error:
        reason = "Fastly did not answer"
        raise PurgeError(reason) from error
    return HTTPResponse(status=response.status_code, body=response.content)


purger = AsyncPurger(send, Fastly(service_id="your service", token="your token"))


@cache(ttl=600, tags=["products", "product:{product_id}"])
async def get_product(product_id: int) -> str:
    return names[product_id]


@purger.purges(tags=["product:{product_id}"])  # then the CDN
@cache.invalidates(tags=["product:{product_id}"])  # first the cache
async def rename(product_id: int, name: str) -> None:
    names[product_id] = name


async def main() -> None:
    await get_product(1)
    await rename(1, "Teapot")
    assert await get_product(1) == "Teapot"

    await purger.purge_tags("products")  # by hand
    assert purged == [["product:1"], ["products"]]
