# RateLimitMiddleware

[`RateLimitMiddleware`][pashe.asgi.RateLimitMiddleware] applies a [rate limit](../ratelimit/index.md) to an ASGI application.

## Basic usage

```python hl_lines="21-23 32"
--8<-- "web/rate_limit_starlette.py"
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

## Parameters

- [`app`][pashe.asgi.RateLimitMiddleware(app)]: your application, or a route.
- [`limiter`][pashe.asgi.RateLimitMiddleware(limiter)]: counts the requests in its backend.
- [`limit`][pashe.asgi.RateLimitMiddleware(limit)]: a limit, such as `SlidingWindow.per_minute(100)`.
- [`key`][pashe.asgi.RateLimitMiddleware(key)]: who is limited, from the scope. See [Behind a proxy](#behind-a-proxy).
- [`cost`][pashe.asgi.RateLimitMiddleware(cost)]: how many calls a request counts as.
- [`fail_open`][pashe.asgi.RateLimitMiddleware(fail_open)]: lets requests through a failing backend.

## Behind a proxy

!!! warning "`key` is required"

    Behind a proxy, the connection's address is the proxy's address. Take the client from a
    header your proxy sets.

## Frameworks

[Starlette](../frameworks/asgi/starlette.md#route-limit), [Litestar](../frameworks/asgi/litestar.md#route-limit) and
[FastAPI](../frameworks/asgi/fastapi.md#route-limit) show a limit of one route.

## Which to take

- [`RateLimitMiddleware`][pashe.asgi.RateLimitMiddleware], from `pashe.asgi`, limits the whole
  application in any ASGI framework, or one route in Starlette or Litestar.
- [`rate_limit`](../frameworks/asgi/fastapi.md), from `pashe.contrib.fastapi`, limits one FastAPI route, or limits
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
