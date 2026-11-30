import httpx

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.contrib.cdn import HttpRequest, HttpResponse, PurgeError
from pashe.contrib.cdn.fastly import AsyncFastlyService

cache = AsyncCache(AsyncMemoryBackend())
names = {1: "Kettle"}  # the database of the page
purged: list[bytes] = []


def cloudflare(request: httpx.Request) -> httpx.Response:
    purged.append(request.content)  # stands in for Cloudflare
    return httpx.Response(200, json={"success": True})


client = httpx.AsyncClient(timeout=5, transport=httpx.MockTransport(cloudflare))  # yours has no transport


async def send(request: HttpRequest) -> HttpResponse:
    try:
        response = await client.request(
            request.method, request.url, headers=dict(request.headers), content=request.body
        )
    except httpx.TransportError as error:
        reason = "Cloudflare did not answer"
        raise PurgeError(reason) from error
    return HttpResponse(status=response.status_code, body=response.content)


service = AsyncFastlyService(send, service_id="your service", token="your token")


@cache(ttl=600, tags=["products", "product:{product_id}"])
async def get_product(product_id: int) -> str:
    return names[product_id]


@service.purges(tags=["product:{product_id}"])  # then the CDN
@cache.invalidates(tags=["product:{product_id}"])  # first the cache
async def rename(product_id: int, name: str) -> None:
    names[product_id] = name


async def main() -> None:
    await get_product(1)
    await rename(1, "Teapot")
    assert await get_product(1) == "Teapot"

    await service.purge_tags("products")  # by hand
    assert purged == [b'{"tags": ["product:1"]}', b'{"tags": ["products"]}']
