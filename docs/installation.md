# Installation

pashe needs Python 3.12 or later and nothing else. Every integration comes as an extra.

## pashe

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

## Extras

To install an extra, name it in brackets, several with commas:

```sh
pip install "pashe[redis,msgspec]"
```

### Backends and buses

| Extra | What it brings |
| --- | --- |
| `"pashe[redis]"` | :simple-redis:{ .brand-redis } backends and invalidation buses over Redis, Valkey, Dragonfly, KeyDB and Garnet: `pashe.contrib.redis` |
| `"pashe[psycopg]"` | Postgres backends and invalidation buses, sync and async, through psycopg 3: `pashe.contrib.psycopg` |
| `"pashe[asyncpg]"` | an async Postgres backend and invalidation bus, through asyncpg: `pashe.contrib.asyncpg` |
| `"pashe[nats]"` | an async invalidation bus over NATS: `pashe.contrib.nats` |

### Codecs, compression and encryption

| Extra | What it brings |
| --- | --- |
| `"pashe[msgspec]"` | the fastest codecs, which rebuild dataclasses and `msgspec.Struct`s |
| `"pashe[pydantic]"` | a codec that rebuilds pydantic models |
| `"pashe[orjson]"` | a fast JSON codec |
| `"pashe[zstd]"` | the zstd compressor, from the standard library on Python 3.14 |
| `"pashe[lz4]"` | the LZ4 compressor, through `cramjam` |
| `"pashe[cryptography]"` | the AES cipher, which encrypts what is stored |

### Web frameworks

| Extra | What it brings |
| --- | --- |
| `"pashe[django]"` | the cache of Django over a pashe cache: `pashe.contrib.django` |
| `"pashe[sqlalchemy]"` | `after_commit`: a callback, such as an invalidation, after a commit of a SQLAlchemy session, `AsyncSession` too |
| `"pashe[fastapi]"` | :simple-fastapi:{ .brand-fastapi } rate limits of routes and their HTTP errors |

### Metrics and errors

| Extra | What it brings |
| --- | --- |
| `"pashe[opentelemetry]"` | the metrics of caches through the OpenTelemetry API: `pashe.contrib.opentelemetry` |
| `"pashe[prometheus]"` | the same metrics through `prometheus_client`: `pashe.contrib.prometheus` |
| `"pashe[sentry]"` | the errors caches work around as breadcrumbs in Sentry: `pashe.contrib.sentry` |

### Everything

`"pashe[all]"` installs every extra.

## Without an extra

You don't need an extra for the HTTP caching middlewares in `pashe.asgi` and `pashe.wsgi`. The
same goes for `RateLimitMiddleware` in `pashe.asgi`, which works with Starlette, Litestar and any
ASGI application.

!!! tip "Pick a codec that rebuilds your types"

    The default `JSONCodec` stores what JSON can hold, as it is: dicts, lists, strings, numbers
    and `TypedDict`s. If a function returns a dataclass or a model, the decorator refuses it. Do
    your functions return those? Install `msgspec` or `pydantic` and give the cache their codec, as
    [Recommended setup](concepts/recommended.md) shows.

## Missing extras

If you import a module whose extra isn't installed, you get `MissingExtraError`, a
`ModuleNotFoundError`. Its message tells you the command that installs the extra.
