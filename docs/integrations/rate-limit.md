# RateLimitMiddleware

[`RateLimitMiddleware`][pashe.asgi.RateLimitMiddleware] applies a [rate limit](../concepts/rate-limiter/index.md) to an
application: the one of `pashe.asgi` to an async one, the one of `pashe.wsgi` to a sync one.

## Basic usage

```python hl_lines="13 21-23 32"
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

The FastAPI dependency [`rate_limit`](frameworks/fastapi.md#rate_limit) takes the same ones.

### `limiter`

[`limiter`][pashe.asgi.RateLimitMiddleware(limiter)] counts the requests in its backend.

### `limit`

[`limit`][pashe.asgi.RateLimitMiddleware(limit)] is how many requests pass, such as `SlidingWindow.per_minute(100)`: see
[Which limit to take](../concepts/rate-limiter/index.md#choosing-a-limit).

### `key`

[`key`][pashe.asgi.RateLimitMiddleware(key)] is required: it tells whose the request is. Behind a proxy, the
connection's address is the proxy's address, so take the client from what your proxy sets.

!!! failure "Don't: take the first address of X-Forwarded-For"

    ```python hl_lines="10"
    --8<-- "mistakes/forwarded_for_wrong.py"

    --8<-- "mistakes/forwarded_for_wrong.use"
    ```

!!! success "Do: take the address your proxy gives"

    ```python hl_lines="10"
    --8<-- "mistakes/forwarded_for_right.py"

    --8<-- "mistakes/forwarded_for_right.use"
    ```

### `cost`

[`cost`][pashe.asgi.RateLimitMiddleware(cost)]: how many calls a request counts as: see
[`cost`](../concepts/rate-limiter/index.md#cost).

### `fail_open`

[`fail_open`][pashe.asgi.RateLimitMiddleware(fail_open)]: it lets requests through a failing backend: see
[`fail_open`](../concepts/rate-limiter/index.md#fail_open).

## Under WSGI

The middleware of `pashe.wsgi` takes a `RateLimiter`, and its `key` takes the WSGI environment, such as
`environ["REMOTE_ADDR"]`.

## Frameworks

[Starlette](frameworks/starlette.md#route), [Litestar](frameworks/litestar.md#route) and
[FastAPI](frameworks/fastapi.md#route) show a limit of one route.

## Choosing one

- [`RateLimitMiddleware`][pashe.asgi.RateLimitMiddleware], from `pashe.asgi`, limits the whole
  application in any ASGI framework, or one route in Starlette or Litestar.
- [`rate_limit`](frameworks/fastapi.md), from `pashe.contrib.fastapi`, limits one FastAPI route, or limits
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
