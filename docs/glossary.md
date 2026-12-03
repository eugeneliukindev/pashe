# Glossary

These are the words the docs use, one word for each thing. A word that's part of the API is in
code.

## Where things run and live

| Word | What it is |
| --- | --- |
| cache | the object you decorate functions with: `Cache`, or `AsyncCache` for `async def` code |
| backend | where a cache stores its entries: `MemoryBackend`, `SQLiteBackend`, `RedisBackend`, `PsycopgBackend`, `MemcachedBackend`, `NearCacheBackend` |
| server | a Redis server, or Valkey, Dragonfly, KeyDB or Garnet, that a `RedisBackend` talks to, a memcached that a `MemcachedBackend` talks to, or a Postgres that a `PsycopgBackend` talks to; an HTTP server such as gunicorn or uvicorn is a WSGI or ASGI server |
| process | one running copy of your application, such as a worker of gunicorn |
| machine | a computer or a virtual machine that runs processes |
| service | your application as a whole: all its processes on all machines |
| sync, async | the two sides of pashe: `Cache` with `def` functions, or `AsyncCache` with `async def` ones; a function on a cache's side is `def` for a `Cache` and `async def` for an `AsyncCache` |

A feature that lives in the backend works for every process that uses that backend. A feature
that lives in the cache works only in its own process. See
[Where each feature works](choosing.md#where-each-feature-works).

## Calls and what they store

| Word | What it is |
| --- | --- |
| function | a function you decorate with `@cache(...)`; once decorated, it's a cached function |
| source | what the function asks: a database, an API, a slow computation |
| result | what the function returns |
| `key` | the name an entry is stored under: the cache's `prefix`, then the call's key |
| prefix | the start of every key a cache writes: `Cache(prefix="app:")` |
| template | a key or a tag with argument names in braces, such as `"user:{user_id}"`; each call fills them in |
| digest | a short hash of an argument, such as `{filters:blake2b}`, for a value that has no stable text or shouldn't show up in a key |
| entry | what the backend stores for a key: the result, and how long it's fresh |
| hit, miss | a call answered from an entry, or one that has to load |
| load | running the function on a miss, to get a result and store it |
| refresh | a load that replaces a stored result: `refresh()` does it now, and `while_revalidate`, `if_slow` and `refresh_early` do it in the background |
| fresh, stale | an entry within its `ttl`, or past it and still kept, as `Stale` allows |
| expire | what an entry does when its `ttl` ends: it turns stale, or a miss when no window of `Stale` keeps it |
| lifetime | how long an entry stays in the backend: its `ttl`, then the windows of `Stale`, as Varnish counts TTL and grace |
| stale window | how long past its `ttl` a stale result is still returned, one for each case of `Stale` |
| tag | a name for a group of results; `invalidate_tags` turns them all into misses at once |
| own tags | the two tags pashe gives every entry besides yours, one of its function and one of the cache, so `invalidate_all` needs no scan; they start with `__` |
| invalidate | make results misses at once, so the next calls load; the entries stay in the backend until their TTL ends: `invalidate_tags`, `invalidate_all` |
| delete | remove an entry from the backend now, so it takes no more space: `delete` of a cached function, `delete` and `delete_many` of values |
| value | what `cache.values(...)` stores by a key of yours: data your code writes, or loads with `get_or_load`; what a function returns is a result |
| not found | an error of your function that means "there's no such data", stored as an entry by `NotFound`: the next calls raise `NotFoundError` without asking the source |

## Around the calls

| Word | What it is |
| --- | --- |
| stampede | many calls that miss one key at once and all ask the source; `Stampede` shares their load. Also called a dogpile, a thundering herd or a cache avalanche; sharing one load is a single flight |
| cache aside | what a cached function is: on a miss it loads from the source and stores the result |
| SWR | stale-while-revalidate: `Stale(while_revalidate=...)` |
| TTL jitter | `Stampede(jitter=...)`: TTLs spread at random, so entries stored together don't expire together |
| early refresh | a refresh of a fresh result before its TTL ends, so a key read often never goes stale: `Stampede(refresh_early=...)`, in a window or as `XFetch` says |
| load limits | how much a load may cost the source: `Load(max_at_once=..., timeout=...)` |
| memo | `pashe.memo()`: the answers of one request kept in memory, so it reads each key once |
| near cache | `NearCacheBackend`: copies of hot entries in each process, in front of a shared backend |
| copy | an entry a near cache stores in the memory of one process; it's dropped when the bus says the key changed |
| local, shared | the memory of a near cache in this process, and the backend behind it |
| bus | what tells the near cache in every process that keys changed: `RedisPubSubBus`, `PsycopgBus`, `AsyncNATSBus` |
| invalidation | how near caches tell each other which keys changed, so each drops its copies: the `bus` of a `NearCacheBackend`; `invalidate_tags` is another thing, of results |
| store, keep | put somewhere, and leave there for a time |
| publish, subscribe | send the keys that changed over a bus, and receive them |
| drop, clear | remove the copy of one key, and remove every copy |
| lost | a bus whose connection is gone; until it is back the near cache has no copies |
| backoff | how long to wait before the next try: `Backoff` |
| pool | the connections of a process to Postgres, of `psycopg_pool` or asyncpg; it belongs to the application |
| table | where a `PsycopgBackend` stores its entries |
| fallback | where a cache stores what it loads while its backend fails: `Fallback` |
| breaker | what skips a backend that's down, for a while: `CircuitBreaker` |
| lock | a lock in the backend that one holder takes at a time, or `max_holders` of them: `Locks` takes them |
| holder | whoever has taken a lock; a lock lets in one holder at a time, or `max_holders` of them |
| rate limit | a count of calls per key and window that refuses those over it: `SlidingWindow`, `FixedWindow`, counted by `RateLimiter` |
| window | the span of time a rate limit counts calls in, such as a minute; not a stale window |
| hook | what a cache tells how it answered each call, and each error it worked around: `Hook` |
| sharing | who may keep an HTTP response: the client, every shared cache, or a CDN by its own header: `Sharing` |
| codec, compressor, cipher | how a result turns into bytes, how those bytes shrink, and how they become unreadable: `Codec`, `Compressor`, `Cipher` |
