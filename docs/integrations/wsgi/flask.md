# Flask

| | |
| --- | --- |
| Needs | Flask |

It keeps its WSGI application in `app.wsgi_app`, so the middleware of [`pashe.wsgi`][pashe.wsgi] goes there.

## Application

[`CacheHeadersMiddleware`](../asgi/cache-headers/index.md) wraps it:

```python hl_lines="9"
from flask import Flask
from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.wsgi import CacheHeadersMiddleware
from pashe.web import CacheHeadersHook

headers = CacheHeadersHook()
cache = Cache(MemoryBackend(), hooks=[headers])  # this process alone
app = Flask(__name__)
app.wsgi_app = CacheHeadersMiddleware(app.wsgi_app, hook=headers)

@cache(ttl=60, key="product:{product_id}")
def get_product(product_id: int) -> dict:
    return {"id": product_id, "name": "Kettle"}  # your query

@app.get("/products/<int:product_id>")
def product(product_id: int) -> dict:
    return get_product(product_id)
```

The cache isn't tied to the application, so there's no extension to set up.
