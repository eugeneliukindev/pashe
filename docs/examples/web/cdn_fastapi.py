# --8<-- [start:show]
from fastapi import FastAPI

from pashe import AsyncCache
from pashe.asgi import CacheHeadersHook, CacheHeadersMiddleware, Sharing, TagHeader
from pashe.backends import AsyncMemoryBackend
from pashe.options import Stale

headers = CacheHeadersHook()
cache = AsyncCache(AsyncMemoryBackend(), hooks=[headers])
app = FastAPI()
app.add_middleware(CacheHeadersMiddleware, hook=headers, sharing=Sharing.CDN, tag_header=TagHeader.CACHE_TAG)


@cache(ttl=60, key="product:{product_id}", tags=["products", "product:{product_id}"], stale=Stale(while_revalidate=30))
async def get_product(product_id: int) -> dict[str, object]:
    return {"id": product_id, "name": "Kettle"}


@app.get("/products/{product_id}")
async def product(product_id: int) -> dict[str, object]:
    return await get_product(product_id)


# --8<-- [end:show]
