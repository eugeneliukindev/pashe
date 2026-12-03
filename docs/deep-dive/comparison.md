# pashe and other libraries

Here's how pashe compares with the caching libraries Python services use most often. The other
columns come from the PyPI releases as of November 2026: cachetools 8.0.3, aiocache 0.12.3,
cashews 7.6.0 and dogpile.cache 1.5.0. We read their docs and their source.

## Features

| | pashe | cachetools | aiocache | cashews | dogpile.cache |
| --- | --- | --- | --- | --- | --- |
| Sync and async | both, one API | sync | async | async | sync |
| Shared by processes | Redis, Valkey, Dragonfly, KeyDB and Garnet, on one node or a cluster; Postgres, Memcached, SQLite | no, the process's memory | Redis, Memcached | Redis, Redis Cluster, a disk cache | Redis, Redis Cluster, Valkey, Memcached, DBM files |
| Keys from templates | `"user:{user.id}"`, with digests | a key function | a key function | `"user:{user.id}"` | a key function |
| Values by keys of yours | `cache.values(...)`, with the options of a cached function | `cache[key]` | `get`, `set`, `delete` | `get`, `set`, `delete` | `get_or_create` of a region |
| Dropping everything | `invalidate_all`, with no scan; `delete_all`, by a scan | `clear()` | `clear()` of a namespace | `clear()`, `delete_match` | `invalidate()` of a region |
| Invalidating a group | tags: one call, no set of keys kept | no | no | tags: a set of keys kept per tag | a whole region at once |
| Stale results | while revalidating, on an error, when slow; refresh before the TTL, in its last seconds or by XFetch | no | no | an early refresh, on an error | while one caller refreshes |
| Stampedes, in a process | one load per key, a limit of loads at once, a timeout of a load | with a lock you give | `@cached_stampede`: a lock in the backend | one load per key | one load per key |
| Stampedes, across processes | a lock in the backend | no | a lock in the backend | a lock in the backend | a lock in Redis, Valkey or Memcached |
| Locks and rate limits | both, with ASGI and FastAPI | no | locks marked as not for consistency | both, and a circuit breaker | no |
| Near cache | in front of any backend, by pub/sub of Redis, NOTIFY of Postgres or NATS | no | no | Redis client-side caching | no |
| caching "not found" | the errors you name, for a TTL of their own | caches `None` | a cached `None` is a miss | caches `None` and errors | caches `None` |
| A failing backend | a fallback in memory, a circuit breaker | no | no | no | no |
| Metrics | Prometheus, OpenTelemetry, Sentry, logging | hit and miss counts | plugins for timing and hit ratio | middleware, Prometheus | logging |
| Typed | `py.typed`, the signature of your function kept | `py.typed` | no, in the release | `py.typed` | `py.typed` |
| Values | JSON, orjson, msgspec, pydantic, bytes, signed pickle; gzip, zstd, LZ4; AES | objects in memory | JSON, pickle, msgpack | pickle, JSON; gzip, zlib | pickle, or what you give |

## Other libraries

- **One process, and nothing else:** use cachetools. It keeps objects as they are, without
  encoding them, and needs no backend.
- **A large sync codebase on dogpile.cache:** its regions and their invalidation are mature, so
  moving away gains you little.
- **Async code and a disk cache through `diskcache`:** use cashews. pashe stores entries on disk
  with its SQLite backend instead.

## Differences

- **One API for sync and async code.** A service with both, such as a web app and its workers,
  uses one cache and one set of options.
- **A tag costs the same however many entries it covers.** A tag has a version, a random value,
  and every entry remembers it. An invalidation changes the version, so there's no list of
  keys to keep, read or delete. See [How it works](../concepts.md#tags).
- **Failure is part of the design.** You get stale results while the source fails or hangs. A
  fallback keeps loads from reaching the source while Redis is down. A circuit breaker stops
  waiting on a backend that's gone.
- **The result's type is kept.** A stored result decodes as the return annotation. If the codec
  can't rebuild a type, pashe refuses it when you decorate the function. See
  [Types](../concepts/cache/codecs/types.md).

pashe isn't released yet, so its API can still change, as the [changelog](changelog.md) says.
