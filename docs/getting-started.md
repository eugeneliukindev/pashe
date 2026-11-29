# Getting started

## Install

pashe needs Python 3.12 or later and nothing else. Every integration comes as an extra.

=== ":simple-uv:{ .brand-uv } uv"

    ```sh
    uv add pashe
    ```

=== ":simple-poetry:{ .brand-poetry } poetry"

    ```sh
    poetry add pashe
    ```

=== ":simple-pypi:{ .brand-pypi } pip"

    ```sh
    pip install pashe
    ```

Extras for backends and buses:

| Extra | What it brings |
| --- | --- |
| `"pashe[redis]"` | :simple-redis:{ .brand-redis } Redis and Valkey backends and invalidation buses: `pashe.contrib.redis` |

Extras for codecs and compression:

| Extra | What it brings |
| --- | --- |
| `"pashe[msgspec]"` | the fastest codecs, which rebuild dataclasses and `msgspec.Struct`s |
| `"pashe[pydantic]"` | a codec that rebuilds pydantic models |
| `"pashe[orjson]"` | a fast JSON codec |
| `"pashe[zstd]"` | the zstd compressor, from the standard library on Python 3.14 |

Extras for web frameworks:

| Extra | What it brings |
| --- | --- |
| `"pashe[django]"` | the cache of Django over a pashe cache, and tags invalidated after a commit |
| `"pashe[sqlalchemy]"` | `after_commit`: a callback, such as an invalidation, after a commit of a SQLAlchemy session, `AsyncSession` too |
| `"pashe[fastapi]"` | :simple-fastapi:{ .brand-fastapi } rate limits of routes and their HTTP errors |

Extras for metrics and errors:

| Extra | What it brings |
| --- | --- |
| `"pashe[opentelemetry]"` | the metrics of caches through the OpenTelemetry API: `pashe.contrib.opentelemetry` |
| `"pashe[prometheus]"` | the same metrics through `prometheus_client`: `pashe.contrib.prometheus` |
| `"pashe[sentry]"` | the errors caches work around as breadcrumbs in Sentry: `pashe.contrib.sentry` |
| `"pashe[all]"` | every extra |

You don't need an extra for the HTTP caching middlewares in `pashe.asgi` and `pashe.wsgi`. The
same goes for `RateLimitMiddleware` in `pashe.asgi`, which works with Starlette, Litestar and any
ASGI application.

!!! tip "Pick a codec that rebuilds your types"

    The default `JsonCodec` stores what JSON can hold, as it is: dicts, lists, strings, numbers
    and `TypedDict`s. If a function returns a dataclass or a model, the decorator refuses it. Do
    your functions return those? Install `msgspec` or `pydantic` and give the cache their codec, as
    [Recommended setup](guides/setup/recommended.md) shows.

!!! note

    If you import a module whose extra isn't installed, you get `MissingExtraError`, a
    `ModuleNotFoundError`. Its message tells you the command that installs the extra.

## A cache

A cache stores its entries in a backend. In production that's Redis, which every process
shares. In tests, or in a single process, memory works too:

=== "Sync"

    ```python
    --8<-- "getting_started/cache_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "getting_started/cache_async.py"
    ```

!!! warning "redis-py before 8: pass `socket_timeout`"

    Before version 8, a redis-py client waits forever, and the backend refuses it. Create it as
    `Redis.from_url(url, socket_timeout=1)`: see [Redis and Valkey](guides/setup/backends/redis.md).

`prefix` goes in front of every key, so several services can share one Redis.

Close the cache when your application stops, or use it as a context manager. It closes its
backend and its fallback, and it closes each one even if the other fails to close. In a script,
use a `with` block. In an application, close the cache in its lifespan, as here with FastAPI:

=== "Sync"

    ```python
    --8<-- "getting_started/close_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "getting_started/close_async.py"
    ```

## A cached function

Decorate a function with the cache. Its arguments make the key, and its return annotation tells
pashe what type the stored result decodes to:

=== "Sync"

    ```python
    --8<-- "getting_started/function_sync.py:function"
    --8<-- "getting_started/function_sync.py:calls"
    ```

=== "Async"

    ```python
    --8<-- "getting_started/function_async.py:function"
    --8<-- "getting_started/function_async.py:calls"
    ```

The result lives in Redis under the prefix and the key, until its TTL ends:

```console title="What the cache keeps in Redis"
$ redis-cli KEYS 'app:*'
1) "app:user:1"
$ redis-cli TTL app:user:1
(integer) 300
```

The cached function keeps your function's signature and adds methods of its own. Here are three,
and [Caching a function](guides/caching/decorator.md#reading-and-writing-a-result) shows them all:

=== "Sync"

    ```python hl_lines="17-19"
    --8<-- "getting_started/function_sync.py:function"
    --8<-- "getting_started/function_sync.py:methods"
    ```

=== "Async"

    ```python hl_lines="17-19"
    --8<-- "getting_started/function_async.py:function"
    --8<-- "getting_started/function_async.py:methods"
    ```

## Keep it fresh

Your data changes at the source. When you change it, drop the cached results, or let them
expire:

=== "Sync"

    ```python
    --8<-- "getting_started/fresh_sync.py:show"
    ```

=== "Async"

    ```python
    --8<-- "getting_started/fresh_async.py:show"
    ```

## Next

The guides go in the order you'll work: set a cache up, use it, tune it, then run it. Each page
builds on the ones before it, and the link at the bottom of a page takes you to the next.

- [Core concepts](concepts.md): how pashe answers a cached call, and the words the guides use.
- [Setting up a cache](guides/setup/cache.md): every option of a cache, then its backend, near
  cache, codec, compressor and fallback.
- [Caching](guides/caching/decorator.md): the decorator, keys, the TTL, types, batches, slots,
  entries by keys of yours, and one read per request.
- [Options](guides/options/index.md): `Stale`, `Stampede`, `Load`, `Store` and `Negative`, one page
  each, in the order of the decorator.
- [Invalidation](guides/invalidation/tags.md): tags, everything at once, and writes that
  invalidate.
- [Web](guides/web/headers.md): caching headers, whole responses, a CDN.
- [Locks and rate limits](guides/locks.md): for calls, for HTTP requests, and for FastAPI routes.
- [Observability](guides/observability/hooks.md): hooks, stats, logs, OpenTelemetry, Prometheus
  and Sentry.
- [In production](guides/choosing.md): what to choose, testing, troubleshooting, migrating, and
  a whole shop as an example.
