# Production checklist

Before your first deploy, go through this list. Each line links to the page that explains it, so you only read what you
don't know yet.

## Redis and other servers

- [ ] The client has a `socket_timeout`, such as `1`: a Redis that hangs then fails the call instead of holding it.
  See [`RedisBackend`](../concepts/backends/redis-backend.md#timeouts).
- [ ] redis-py doesn't retry a failed command: `retry=Retry(NoBackoff(), retries=0)`. Its default waits for more than
  4 seconds. See [Survive a Redis outage](../recipes/outage.md).
- [ ] Each service has a `prefix` of its own, such as `"shop:"`, when services share one Redis. See
  [`prefix`](../concepts/cache/index.md#share-one-redis-between-services).
- [ ] Postgres: the table is created in a migration with
  [`create_table`](../concepts/backends/postgres-backend.md#create-the-table), and
  [`delete_expired`](../concepts/backends/postgres-backend.md#remove-expired-rows) runs on a schedule.
- [ ] SQLite: the file has a [`max_entries`](../concepts/backends/sqlite-backend.md#bound-the-file) when its entries have
  no TTL.

## When something fails

- [ ] The cache has a [`Fallback`](../concepts/cache/fallback.md) in memory, so an outage of Redis doesn't send every
  call to your database.
- [ ] The backend has a [`CircuitBreaker`](../concepts/breakers/circuit-breaker.md), so calls stop waiting for a
  server that's down.
- [ ] Functions whose source fails now and then have
  [`Stale(if_error=...)`](../concepts/cache/options/stale.md#answer-while-the-source-is-down).
- [ ] Expensive loads have [`Stampede(lock_ttl=...)`](../concepts/cache/options/stampede.md#share-one-load-across-processes), and an async
  cache has [`Load(timeout=...)`](../concepts/cache/options/load.md#stop-a-load-that-hangs).

## What you see

- [ ] Every cache has a hook: [`LoggingHook`](../concepts/hooks/logging.md) at least. Without one, nobody sees the errors
  the cache works around.
- [ ] Your metrics count calls by status and errors by operation:
  [Prometheus](../concepts/hooks/prometheus.md) or [OpenTelemetry](../concepts/hooks/opentelemetry-metrics.md).
- [ ] An alert fires when the breaker opens, or the share of `on_error` calls grows.

## Secrets and data

!!! danger "A miss here leaks data or runs code"

    Without these, whoever reads the backend reads your users' data, and whoever writes to it may run code in your
    process through pickle.

- [ ] Personal data in keys goes through `{email:hmac}`, with a [`hmac_key`](../concepts/cache/key.md#keep-personal-data-unreadable)
  kept out of the backend.
- [ ] A [`PickleCodec`](../concepts/cache/codecs/pickle.md) has a `secret` kept out of the backend, or the cache uses
  another codec.
- [ ] Values others must not read go through an [`AESCipher`](../concepts/cache/ciphers/aes.md).

## The web

!!! warning "A shared response reaches the wrong user"

    A response a proxy or a CDN caches as public goes to every client, with the data of the first.

- [ ] [`CacheHeadersMiddleware`](../integrations/http-caching/cache-headers.md) keeps `Sharing.PRIVATE` unless every
  response is the same for everyone.
- [ ] A rate limit reads the client's address the proxy set, never the first `X-Forwarded-For`. See
  [`RateLimitMiddleware`](../integrations/rate-limit.md).

## The lifecycle

!!! warning "A call before the fork mixes up answers"

    The workers then share its sockets, and a cached call may return the result of another call, with no error.

- [ ] The cache opens and closes in the lifespan of your application. See
  [First cache](../getting-started.md#open-and-close-it).
- [ ] Nothing calls the cache in a process that forks workers, such as gunicorn with `--preload`. See
  [Workers and fork](workers.md).
- [ ] A near cache has a [bus](../concepts/backends/near-cache-backend/invalidation/index.md), so
  copies don't live out their `local_ttl` after a write.
