# FastAPI

!!! note ""

    Needs FastAPI, and the [`fastapi` extra](../../installation.md#web-frameworks) for `rate_limit`.

FastAPI takes a middleware in `app.add_middleware(...)`, for the application; a limit of a route is a dependency.

## Application

[`RateLimitMiddleware`](../rate-limit.md) limits every request.
[`CacheHeadersMiddleware`](../http-caching/cache-headers.md#basic-usage) goes on the same way, as its page shows.

```python hl_lines="9 23"
--8<-- "web/rate_limit_fastapi.py"
```

## Route

`rate_limit` limits a route alone:

```python hl_lines="8 17 30"
--8<-- "web/rate_limit_route_fastapi.py"
```

## `rate_limit`

[`rate_limit`][pashe.contrib.fastapi.rate_limit] is a dependency. It takes the arguments of
[`RateLimitMiddleware`](../rate-limit.md#parameters), and its `key` takes the `Request` and other dependencies.

```python hl_lines="12 29 31 36 41"
--8<-- "web/fastapi_async.py"
```

!!! warning "`key` is required"

    Behind a proxy, the connection's address is the proxy's address. Run uvicorn with `--forwarded-allow-ips`, set to
    your proxy, so [`key`][pashe.contrib.fastapi.rate_limit(key)] reads the client's. Never take the first address of
    `X-Forwarded-For`: the client writes it.

### Parameters

It takes the [parameters of `RateLimitMiddleware`](../rate-limit.md#parameters), and its
[`key`][pashe.contrib.fastapi.rate_limit(key)] is a dependency: it takes the `Request` and whatever other dependencies
give, such as the current user.

### Counting

`rate_limit` counts every request to the route. It tells the client what's left in
`RateLimit-Limit`, `RateLimit-Remaining` and `RateLimit-Reset`. Over the limit, it raises
[`RateLimitedError`][pashe.errors.RateLimitedError]: answer it with [`rate_limited`](#rate_limited), or with a handler
of your own in the error format your API already uses, as the example above does.

### Responses

A request within the limit shows how much is left:

```console hl_lines="5 6 7"
$ curl -i 'http://localhost:8000/search?query=kettle'
HTTP/1.1 200 OK
content-length: 10
content-type: application/json
ratelimit-limit: 100
ratelimit-remaining: 99
ratelimit-reset: 18

[{"id":1}]
```

The 101st request within the minute is refused by the `RateLimitedError` handler above:

```console hl_lines="2 3"
$ curl -i 'http://localhost:8000/search?query=kettle'
HTTP/1.1 429 Too Many Requests
retry-after: 19
content-length: 46
content-type: application/json

{"detail":"rate limited, retry after 18.351s"}
```

## `rate_limited`

[`rate_limited`][pashe.contrib.fastapi.rate_limited] answers a `RateLimitedError` as
[`RateLimitMiddleware`](../rate-limit.md) does: `429 Too Many Requests` with `Retry-After`. Give it to the application, as
the [route](#route) above does:

```python
app.add_exception_handler(RateLimitedError, rate_limited)
```
