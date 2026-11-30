import httpx

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.contrib.cdn import HttpRequest, HttpResponse, PurgeError
from pashe.contrib.cdn.fastly import FastlyService

cache = Cache(MemoryBackend())
names = {1: "Kettle"}  # the database of the page
purged: list[bytes] = []


def cloudflare(request: httpx.Request) -> httpx.Response:
    purged.append(request.content)  # stands in for Cloudflare
    return httpx.Response(200, json={"success": True})


client = httpx.Client(timeout=5, transport=httpx.MockTransport(cloudflare))  # yours has no transport


def send(request: HttpRequest) -> HttpResponse:
    try:
        response = client.request(request.method, request.url, headers=dict(request.headers), content=request.body)
    except httpx.TransportError as error:
        reason = "Cloudflare did not answer"
        raise PurgeError(reason) from error
    return HttpResponse(status=response.status_code, body=response.content)


service = FastlyService(send, service_id="your service", token="your token")


@cache(ttl=600, tags=["products", "product:{product_id}"])
def get_product(product_id: int) -> str:
    return names[product_id]


@service.purges(tags=["product:{product_id}"])  # then the CDN
@cache.invalidates(tags=["product:{product_id}"])  # first the cache
def rename(product_id: int, name: str) -> None:
    names[product_id] = name


def main() -> None:
    get_product(1)
    rename(1, "Teapot")
    assert get_product(1) == "Teapot"

    service.purge_tags("products")  # by hand
    assert purged == [b'{"tags": ["product:1"]}', b'{"tags": ["products"]}']
