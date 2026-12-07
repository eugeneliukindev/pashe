---
social:
  cards_layout_options:
    title: Stale results, no stampedes, tags without scans
---

<div class="pashe-hero" markdown>

![pashe](images/logo.svg){ .pashe-hero__logo width="148" height="148" }

# pashe

<p class="pashe-hero__tagline">Caching for Python services that run as many processes.</p>

[![Tests](https://github.com/eugeneliukindev/pashe/actions/workflows/test.yml/badge.svg)](https://github.com/eugeneliukindev/pashe/actions/workflows/test.yml)
[![Docs](https://github.com/eugeneliukindev/pashe/actions/workflows/docs.yml/badge.svg)](https://github.com/eugeneliukindev/pashe/actions/workflows/docs.yml)
[![PyPI version](https://img.shields.io/pypi/v/pashe?logo=pypi&logoColor=white&color=2b5b84)](https://pypi.org/project/pashe/)
[![PyPI downloads](https://img.shields.io/pypi/dm/pashe?color=2b5b84)](https://pypistats.org/packages/pashe)
[![Python
3.12+](https://img.shields.io/badge/python-3.12%2B-2b5b84?logo=python&logoColor=white)](https://www.python.org)
[![Checked with mypy](https://www.mypy-lang.org/static/mypy_badge.svg)](https://mypy-lang.org) [![Checked with
pyright](https://microsoft.github.io/pyright/img/pyright_badge.svg)](https://microsoft.github.io/pyright) [![Checked with
pyrefly](https://img.shields.io/endpoint?url=https://pyrefly.org/badge.json)](https://pyrefly.org) [![Lint:
ruff](https://img.shields.io/badge/lint-ruff-2b5b84?logo=ruff&logoColor=white)](https://docs.astral.sh/ruff) [![Format:
ruff
format](https://img.shields.io/badge/format-ruff%20format-2b5b84?logo=ruff&logoColor=white)](https://docs.astral.sh/ruff/formatter)
[![License: MIT](https://img.shields.io/badge/license-MIT-f7b500)](https://opensource.org/license/mit)

```sh
pip install "pashe[redis]"
```

[Get started](getting-started.md){ .md-button .md-button--primary }

</div>

!!! abstract "TL;DR"

    - Put `@cache(ttl=300)` on a function: its results live in Redis, Postgres, memcached, SQLite or memory, and every
      process shares them.
    - A slow or failing source answers with a stale result, callers of one key share one load, and a fallback works
      while Redis is down.
    - Tags invalidate groups of results at once; locks, rate limits and a near cache come in the box.
    - Sync and async with one API, typed to the max, tested against real servers.
    - No dependencies of its own: the client of your server, a faster codec and the rest come as extras you pick.

=== "Sync"

    ```python hl_lines="1-2 4 7"
    --8<-- "index/quick_start_sync.py"

    --8<-- "index/quick_start_sync.use"
    ```

=== "Async"

    ```python hl_lines="1-2 4 7"
    --8<-- "index/quick_start_async.py"

    --8<-- "index/quick_start_async.use"
    ```

Swap `MemoryBackend` for Redis, and every process of your service shares the result: [First cache](getting-started.md)
takes you there in two minutes.

<div class="grid cards" markdown>

-   :material-database:{ .lg .middle } **The backend you already run**

    ---

    [Redis, Valkey, Dragonfly, KeyDB, Garnet](concepts/backends/index.md#supported-servers) and
    their clusters, Postgres, memcached, SQLite or memory. Swap one for another in one line.

-   :material-swap-horizontal:{ .lg .middle } **Sync and async, the same API**

    ---

    Use `Cache` for `def` code and `AsyncCache` for `async def` code. The methods are the same;
    on the async side you await them.

-   :material-account-group:{ .lg .middle } **No stampedes**

    ---

    Calls that miss the same key at once share one load in a process. A lock shares it across
    processes, and a result refreshes before its TTL, in its last seconds or as XFetch says.

-   :material-history:{ .lg .middle } **Stale results on purpose**

    ---

    Stale-while-revalidate, stale-if-error and stale-if-slow return an old result while the
    source refreshes, fails or hangs.

-   :material-shield-check:{ .lg .middle } **Up while Redis is down**

    ---

    A [fallback](concepts/cache/fallback.md) in memory serves while Redis is down, and a
    [circuit breaker](concepts/breakers/circuit-breaker.md) stops waiting on a dead server.

-   :material-language-python:{ .lg .middle } **Typed to the max**

    ---

    A cached function keeps the type of the function it caches. A stored result comes back as its
    [return annotation](concepts/cache/codecs/types.md) says. Three type checkers pass with no error:
    mypy and pyrefly in strict mode over the library and its tests, pyright in strict mode over the library.

-   :material-tag-multiple:{ .lg .middle } **Tags without scans**

    ---

    Invalidating tags costs one call to the backend, no matter how many entries they cover.

-   :material-lightning-bolt:{ .lg .middle } **A near cache**

    ---

    A [copy in memory](concepts/backends/near-cache-backend/index.md) answers a hit without a round
    trip, and a bus over Redis, Postgres or NATS drops the copies every process keeps.

-   :material-lock:{ .lg .middle } **Locks and rate limits**

    ---

    [Locks](concepts/locks.md) and [rate limits](concepts/rate-limiter/index.md) over the same
    backend, shared by every process.

-   :material-web:{ .lg .middle } **HTTP caching and CDNs**

    ---

    [`Cache-Control` and `ETag`](integrations/http-caching/cache-headers.md) from the cached calls of
    a request, and [purges](integrations/http-caching/cdn/index.md) of Cloudflare and Fastly.
    FastAPI, Starlette, Litestar, Flask and Django.

-   :material-test-tube:{ .lg .middle } **Tested against real servers**

    ---

    Every backend runs its tests against the servers themselves, in Docker, on CPython and on
    free-threaded Python.

-   :material-chart-line:{ .lg .middle } **Seen in your metrics**

    ---

    [Hooks](concepts/hooks/index.md) for every call and error, with Prometheus, OpenTelemetry,
    Sentry and logging out of the box.

-   :material-alert-circle-check:{ .lg .middle } **Mistakes fail at import**

    ---

    A key that names no parameter, options that can't work together, a type that won't come back:
    each is an [error](errors/usage.md) with a sentence that tells what to do.

-   :material-package-variant-closed:{ .lg .middle } **No dependencies**

    ---

    The core is pure Python with nothing to install. The client of your server, a faster codec or
    a framework come as [extras](installation.md#extras), only the ones you use.

</div>

There's more: [codecs](concepts/cache/codecs/index.md) and [compressors](concepts/cache/compressors/index.md),
[encryption](concepts/cache/ciphers/aes.md) of stored results, and a [memo](concepts/memo.md) for one request.
[How it works](concepts.md) shows how the parts fit.

!!! question "When not to use it"

    One process and nothing else? `cachetools` keeps objects as they are and needs no backend. See
    [pashe and other libraries](deep-dive/comparison.md) and [What pashe doesn't do](deep-dive/non-goals.md).

Writing code with an AI assistant? Give it [`llms.txt`](llms.txt) or [`llms-full.txt`](llms-full.txt), or press
**Copy as Markdown** next to the title of any page.
