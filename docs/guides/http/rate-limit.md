# RateLimitMiddleware

There are two ways to apply [rate limits](../ratelimit.md) to a web application:

- [`RateLimitMiddleware`][pashe.asgi.RateLimitMiddleware], from `pashe.asgi`, limits the whole
  application in any ASGI framework, or one route in Starlette or Litestar.
- [`rate_limit`](../frameworks/fastapi.md), from `pashe.contrib.fastapi`, limits one FastAPI route, or limits
  by a user that other dependencies give you.

Both count the same way. Both report what's left in the same `RateLimit-Limit`,
`RateLimit-Remaining` and `RateLimit-Reset` headers.

The middleware runs before the route. A request over the limit gets `429 Too Many Requests` with
`Retry-After`, and your application never sees it. Its
[`key`][pashe.asgi.RateLimitMiddleware(key)] is a function of the ASGI scope: the client's
address, a header, or `scope["user"]` when an authentication middleware ran first.

The FastAPI dependency runs with the route. It takes the `Request` and whatever other dependencies
produced, such as the current user. It raises `RateLimitedError`, and your handler turns it into a
response in your API's format.

## Parameters

| Parameter | What it is |
| --- | --- |
| [`limiter`][pashe.asgi.RateLimitMiddleware(limiter)] | counts the requests in its backend |
| [`limit`][pashe.asgi.RateLimitMiddleware(limit)] | the limit, such as `SlidingWindow.per_minute(100)` |
| [`key`][pashe.asgi.RateLimitMiddleware(key)] | what a request counts under, from its scope; required |
| [`cost`][pashe.asgi.RateLimitMiddleware(cost)] | how many calls a request counts as |
| [`fail_open`][pashe.asgi.RateLimitMiddleware(fail_open)] | lets a request through when the backend fails; off, it raises `BackendError` |

## Application

=== "Starlette"

    ```python hl_lines="21-23 32"
    --8<-- "web/rate_limit_starlette.py"
    ```

=== "FastAPI"

    ```python
    --8<-- "web/rate_limit_fastapi.py"
    ```

The 101st request within the minute:

```console hl_lines="2 3"
$ curl -i http://localhost:8000/search -H 'X-Forwarded-For: 203.0.113.7'
HTTP/1.1 429 Too Many Requests
retry-after: 19
content-type: text/plain; charset=utf-8
content-length: 17

Too Many Requests
```

## Route

=== "Litestar"

    ```python hl_lines="16 24 32"
    --8<-- "web/rate_limit_litestar.py"
    ```

=== "Starlette"

    ```python
    --8<-- "web/rate_limit_route_starlette.py"
    ```

=== "FastAPI"

    ```python
    --8<-- "web/rate_limit_route_fastapi.py"
    ```

!!! note "mypy and Litestar"

    Litestar types ASGI with TypedDicts, while Starlette, httpx and pashe type it with mappings.
    So mypy refuses any Starlette-style ASGI middleware in `DefineMiddleware`, which is what the
    `type: ignore` above is for. The code runs fine as it is.

!!! warning "`key` is required"

    Behind a proxy, the connection's address is the proxy's address. Take the client from a
    header your proxy sets.
