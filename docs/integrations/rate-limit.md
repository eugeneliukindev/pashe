# Rate limiting

[`RateLimitMiddleware`][pashe.asgi.RateLimitMiddleware] applies a [rate limit](../concepts/rate-limiter/index.md) to an
application: the one of `pashe.asgi` to an async one, the one of `pashe.wsgi` to a sync one.

## Basic usage

```python hl_lines="12-15 17-18 21-23 30-33"
--8<-- "web/rate_limit_starlette.py"
```

!!! check "You should see"

    The 101st request within the minute gets `429`:

    ```console hl_lines="2 3"
    $ curl -i http://localhost:8000/search -H 'X-Forwarded-For: 203.0.113.7'
    HTTP/1.1 429 Too Many Requests
    retry-after: 19
    content-type: text/plain; charset=utf-8
    content-length: 17

    Too Many Requests
    ```

## Set how many requests pass

[`limiter`][pashe.asgi.RateLimitMiddleware(limiter)] counts the requests in its backend.
[`limit`][pashe.asgi.RateLimitMiddleware(limit)] is how many requests pass, such as `SlidingWindow.per_minute(100)`: see
[Which limit to take](../concepts/rate-limiter/index.md#choosing-a-limit).

## Tell whose the request is

[`key`][pashe.asgi.RateLimitMiddleware(key)] is required: it tells whose the request is. Behind a proxy, the
connection's address is the proxy's address, so take the client from what your proxy sets.

!!! failure "Don't: take the first address of X-Forwarded-For"

    ```python hl_lines="1-3 5-6 10"
    --8<-- "mistakes/forwarded_for_wrong.py"

    --8<-- "mistakes/forwarded_for_wrong.use"
    ```

!!! success "Do: take the address your proxy gives"

    ```python hl_lines="1-3 5-6 10"
    --8<-- "mistakes/forwarded_for_right.py"

    --8<-- "mistakes/forwarded_for_right.use"
    ```

## Make a request count more

[`cost`][pashe.asgi.RateLimitMiddleware(cost)] is how many calls a request counts as, as
[`cost`](../concepts/rate-limiter/index.md#cost-more-for-a-heavy-call) tells.

## Let requests through a failing backend

[`fail_open`][pashe.asgi.RateLimitMiddleware(fail_open)] lets requests through a failing backend, as
[`fail_open`](../concepts/rate-limiter/index.md#let-calls-through-while-the-backend-is-down) tells.

## Under WSGI

The middleware of `pashe.wsgi` takes a `RateLimiter`, and its `key` takes the WSGI environment, such as
`environ["REMOTE_ADDR"]`.

## Frameworks

The FastAPI dependency [`rate_limit`](frameworks/fastapi.md#limit-with-a-dependency) takes the same parameters.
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
