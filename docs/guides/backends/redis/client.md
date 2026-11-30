# client

The [`client`][pashe.contrib.redis.RedisBackend(client)] is made by redis-py, with two requirements.
The backend refuses another client when
it's created.

!!! abstract "API Reference"

    [`client`][pashe.contrib.redis.RedisBackend(client)]

1. `decode_responses` is off, because a backend stores bytes.
2. `socket_timeout` is set, so a Redis that hangs fails the call instead of holding it.

## Timeouts

redis-py 8 sets a `socket_timeout` of 5 seconds, so the other examples in these docs leave it out.
Before redis-py 8 a client has none: pass it there.

For a cache, 5 seconds is long: every call waits that long for a Redis that hangs before the
fallback or a breaker steps in. `socket_timeout=1` gives up sooner.

## Retries

redis-py 8 tries a failed command again, up to ten times with growing pauses. When Redis is down, each
call then waits more than 4 seconds, whatever its timeouts are. Turn the retries off for a cache, with
`retry=Retry(NoBackoff(), retries=0)`, as under [Failures](index.md#failures).

## Client-side caching

In sync code, redis-py can cache reads itself. Give `RedisBackend` a client made with
`protocol=3, cache_config=CacheConfig()`, and reads come from memory, with Redis telling the
client when to drop them.

redis-py has no such cache for async clients: there, a [near cache](../near-cache/index.md) does the job.
