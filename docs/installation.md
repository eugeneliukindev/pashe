# Installation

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

To install an extra, name it in brackets, several with commas:

```sh
pip install "pashe[redis,msgspec]"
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
