# Flask

!!! note ""

    Needs Flask.

It keeps its WSGI application in `app.wsgi_app`, so the middleware of [`pashe.wsgi`][pashe.wsgi] goes there.

## Application

[`CacheHeadersMiddleware`](../http-caching/cache-headers.md) wraps it:

```python hl_lines="4 8"
from flask import Flask
from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.wsgi import CacheHeadersMiddleware

cache = Cache(MemoryBackend())  # this process alone
app = Flask(__name__)
app.wsgi_app = CacheHeadersMiddleware(app.wsgi_app)

@cache(ttl=60, key="product:{product_id}")
def get_product(product_id: int) -> dict:
    return {"id": product_id, "name": "Kettle"}  # your query

@app.get("/products/<int:product_id>")
def product(product_id: int) -> dict:
    return get_product(product_id)
```

!!! note "No extension to set up"

    The cache isn't tied to the application.
