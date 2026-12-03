# Cheat sheet

One line for each task. The links lead to the page that explains it.

| You want to | Write |
| --- | --- |
| [cache a function](../concepts/cache/cached.md) | `@cache(ttl=300, key="user:{user_id}")` |
| [give every function the same options](../concepts/cache/options/index.md#set-how-long-a-result-lives) | `Cache(backend, ttl=300, stale=Stale(while_revalidate=60))` |
| [invalidate the results of a tag](../concepts/cache/tags.md) | `cache.invalidate_tags("user:1")` |
| [invalidate them after every write](../concepts/cache/tags.md) | `@cache.invalidates(tags=["user:{user_id}"])` |
| [store values by your keys](../concepts/cache/values.md) | `codes = cache.values("codes", str, ttl=600)` |
| [load many items in one call](../concepts/cache/batch.md) | `@cache.batch(ttl=60, key="price:{}")` |
| [answer with an old result while it refreshes](../concepts/cache/options/stale.md) | `stale=Stale(while_revalidate=30)` |
| [answer with an old result while the source fails](../concepts/cache/options/stale.md#answer-while-the-source-is-down) | `stale=Stale(if_error=600)` |
| [load a key once across processes](../concepts/cache/options/stampede.md#share-one-load-across-processes) | `stampede=Stampede(lock_ttl=10)` |
| [refresh before the TTL ends](../concepts/cache/options/stampede.md) | `stampede=Stampede(refresh_early=XFetch())` |
| [keep "not found" for a while](../concepts/cache/options/not-found.md) | `not_found=NotFound(30, on=UserNotFoundError)` |
| [keep working while Redis is down](../concepts/cache/fallback.md) | `Cache(backend, fallback=Fallback(MemoryBackend()))` |
| [stop asking a server that's down](../concepts/breakers/circuit-breaker.md) | `RedisBackend(client, breaker=CircuitBreaker())` |
| [keep hot keys in memory](../concepts/backends/near-cache-backend/index.md) | `NearCacheBackend(MemoryBackend(), RedisBackend(client), bus=RedisPubSubBus(client))` |
| [run a job in one process at a time](../concepts/locks.md) | `with locks.lock("report", ttl=30):` |
| [limit calls](../concepts/rate-limiter/index.md) | `limiter.count(SlidingWindow.per_minute(100), f"ip:{ip}")` |
| [see what's left of a limit](../concepts/rate-limiter/index.md#read-what-is-left) | `limiter.peek(limit, key)` |
| [read past the cache in one request](../concepts/memo.md) | `with pashe.no_cache():` |
| [read each key once in one request](../concepts/memo.md) | `with pashe.memo():` |
| [see every error the cache works around](../concepts/hooks/logging.md) | `Cache(backend, hooks=[LoggingHook()])` |
| [hash personal data in a key](../concepts/cache/key.md#keep-personal-data-unreadable) | `key="user:{email:hmac}"` |
| [tell browsers and CDNs how long a page is fresh](../integrations/http-caching/cache-headers.md) | `app.add_middleware(CacheHeadersMiddleware)` |
| [purge a CDN after a write](../integrations/http-caching/cdn/purger.md) | `@purger.purges(tags=["product:{product_id}"])` |
