import json

from pashe import AsyncCache
from pashe.asgi import CacheHeadersMiddleware
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())  # this process alone


@cache(ttl=60, key="product:{product_id}")
async def get_product(product_id: int) -> dict:
    return {"id": product_id, "name": "Kettle"}  # your query


async def application(scope, receive, send):  # what a framework gives you
    body = json.dumps(await get_product(1)).encode()
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": body})


app = CacheHeadersMiddleware(application)
