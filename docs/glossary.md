# Glossary

The docs give each thing one word, and each word one thing. A word links to the page about it; the column "In code"
names what the API calls it, and "Also called" what other libraries and standards call it.

## Where it runs

| Word | What it is | In code | Also called |
| --- | --- | --- | --- |
| [process](concepts.md#who-shares-what) | one running copy of your application, such as a worker of gunicorn | | worker |
| machine | a computer or a virtual machine that runs processes | | host, node |
| service | your application as a whole: all its processes on all machines | | |
| server | what a backend talks to: Redis or a server that speaks its protocol, Postgres, memcached; a gunicorn or a uvicorn is an ASGI or a WSGI server | | |
| [sync, async](concepts.md#sync-and-async) | the two sides of pashe, for `def` and `async def` code: one API, awaited on the async side | [`Cache`][pashe.Cache], [`AsyncCache`][pashe.AsyncCache] | |
| [extra](installation.md#extras) | an optional part of pashe with its dependencies, such as `pashe[redis]` | | |

## A call

| Word | What it is | In code | Also called |
| --- | --- | --- | --- |
| [cache](concepts/cache/index.md) | the object you decorate functions with, and the defaults of their options | [`Cache`][pashe.Cache] | |
| [function](concepts/cache/cached.md) | a function you decorate; once decorated, a cached function | [`CachedFunction`][pashe.CachedFunction] | memoized function |
| call | one run of a cached function, with its arguments | | |
| source | what the function asks: a database, an API, a slow computation | | origin, upstream |
| result | what the function returns | | |
| load | a run of the function to get a result and store it | | fetch, compute |
| hit, miss | a call answered from an entry, or one that loads | | |
| [status](concepts/hooks/index.md) | how a call was answered: a hit, a miss, a stale result, not found, the fallback | [`CacheStatus`][pashe.hooks.CacheStatus] | |
| [batch](concepts/cache/batch.md) | a function of many keys at once, which loads only the missing ones | [`@cache.batch`][pashe.Cache.batch] | multi get |

## Entries and time

| Word | What it is | In code | Also called |
| --- | --- | --- | --- |
| entry | what the backend stores under a key: a result or a value, with when it goes stale | | item, record |
| [key](concepts/cache/key.md) | the name of an entry, in three forms: the template of a function, the key of a call, and the key in the backend, which starts with the prefix | [`key`][pashe.Cache.__call__(key)] | |
| prefix | the start of every key a cache writes, so services that share a backend don't meet | [`prefix`][pashe.Cache(prefix)] | namespace |
| template | a key or a tag with argument names in braces, such as `"user:{user_id}"` | | |
| digest | a short hash of an argument in a key, such as `{filters:blake2b}`, for a value with no stable text or one that mustn't show | | |
| [ttl](concepts/cache/options/index.md#set-how-long-a-result-lives) | how long what is stored lives or is held: a result, a "not found", a lock | [`ttl`][pashe.Cache.__call__(ttl)] | time to live, expiry |
| fresh, stale | an entry within its `ttl`, or past it and still kept | | |
| [stale window](concepts/cache/options/stale.md) | how long past its `ttl` a stale result still answers, one for each case of `Stale`; always two words | [`Stale`][pashe.options.Stale] | grace (Varnish), `stale-while-revalidate`, `stale-if-error` (RFC 5861) |
| lifetime | how long an entry stays in the backend: its `ttl`, then its longest stale window | | |
| expire | what an entry does when its `ttl` ends: it turns stale, or goes when no stale window keeps it | | |

## Changing what is stored

| Word | What it is | In code | Also called |
| --- | --- | --- | --- |
| [tag](concepts/cache/tags.md) | a name for a group of results, such as `"user:1"` | [`tags`][pashe.Cache.__call__(tags)] | dependency, label |
| own tags | the two tags pashe gives every entry, of its function and of its cache, so `invalidate_all` needs no scan; they start with `__` | | |
| invalidate | make results misses at once, so the next calls load; their entries stay until their `ttl` ends | [`invalidate_tags`][pashe.Cache.invalidate_tags] | bust, evict |
| hard, soft | how an invalidation leaves a result: a miss, or stale from the moment of the invalidation | [`Invalidation`][pashe.options.Invalidation] | soft purge |
| delete | remove an entry from the backend now | [`delete_all`][pashe.Cache.delete_all] | |
| refresh | a load that replaces a stored result, now or in the background | [`refresh`][pashe.CachedFunction.refresh] | revalidate |
| [value](concepts/cache/values.md) | what your code stores under a key of its own; what a function returns is a result | [`values`][pashe.Cache.values] | |

## Sparing the source

| Word | What it is | In code | Also called |
| --- | --- | --- | --- |
| [stampede](concepts/cache/options/stampede.md) | many calls that miss one key at once and all ask the source | [`Stampede`][pashe.options.Stampede] | dogpile, thundering herd, cache avalanche |
| share loads | one load for every call of a key in a process | [`share_loads`][pashe.options.Stampede(share_loads)] | single flight, request coalescing |
| early refresh | a refresh of a fresh result in the last seconds of its `ttl`, so a key read often never goes stale | [`refresh_early`][pashe.options.Stampede(refresh_early)], [`XFetch`][pashe.options.XFetch] | probabilistic early expiration |
| jitter | a random spread of `ttl`, so entries stored together don't expire together | [`jitter`][pashe.options.Stampede(jitter)] | |
| [load limits](concepts/cache/options/load.md) | how much loading may cost the source | [`Load`][pashe.options.Load] | bulkhead |
| [not found](concepts/cache/options/not-found.md) | an error of your function that means "there's no such data", stored for its own `ttl` | [`NotFound`][pashe.options.NotFound] | negative caching |
| [memo](concepts/memo.md) | the answers of one request kept in memory, so it reads each key once | [`memo`][pashe.memo] | request cache |

## When things fail

| Word | What it is | In code | Also called |
| --- | --- | --- | --- |
| [fallback](concepts/cache/fallback.md) | where a cache stores what it loads while its backend fails | [`Fallback`][pashe.options.Fallback] | |
| [breaker](concepts/breakers/index.md) | what skips a server that's down, for a while; a backend or a bus takes one | [`CircuitBreaker`][pashe.breakers.CircuitBreaker] | circuit breaker |
| backoff | how long to wait before the next try, longer after each failure | [`Backoff`][pashe.options.Backoff] | |

## Near cache

| Word | What it is | In code | Also called |
| --- | --- | --- | --- |
| [near cache](concepts/backends/near-cache-backend/index.md) | copies of hot entries in each process, in front of a shared backend | [`NearCacheBackend`][pashe.backends.NearCacheBackend] | client-side cache, L1/L2 |
| local, shared | the memory of a near cache in this process, and the backend behind it | | L1, L2 |
| copy | an entry a near cache keeps in the memory of one process | | |
| [bus](concepts/backends/near-cache-backend/invalidation/index.md) | what tells the near cache in every process which keys changed | [`bus`][pashe.backends.NearCacheBackend(bus)] | pub/sub channel |
| invalidation | how near caches tell each other which keys changed, so each drops its copies; not `invalidate_tags` | | invalidation messages (Redis) |
| publish, subscribe | send the keys that changed over a bus, and receive them | | |
| drop, clear | remove the copy of one key, and remove every copy; only of copies, a result is invalidated | | |

## Locks and rate limits

| Word | What it is | In code | Also called |
| --- | --- | --- | --- |
| [lock](concepts/locks.md) | a key in the backend that lets in one holder at a time, or `max_holders` | [`Locks`][pashe.Locks] | mutex, semaphore |
| holder | whoever has taken a lock | | |
| fence | the number of one hold of a lock, greater than that of every holder before; the storage refuses a write with a lower one | [`fence`][pashe.locks.Lock.fence] | fencing token |
| [rate limit](concepts/rate-limiter/index.md) | a count of calls per key and window that refuses those over it | [`RateLimiter`][pashe.RateLimiter] | throttling |
| window | the span of time a rate limit counts calls in, such as a minute; never a stale window | [`SlidingWindow`][pashe.limits.SlidingWindow], [`FixedWindow`][pashe.limits.FixedWindow] | |
| [token bucket](concepts/rate-limiter/token-bucket.md) | a rate limit that keeps a pace and lets a burst through: a call takes tokens, which come back one at a time | [`TokenBucket`][pashe.limits.TokenBucket] | GCRA |

## HTTP

| Word | What it is | In code | Also called |
| --- | --- | --- | --- |
| [sharing](integrations/http-caching/cache-headers.md#share-a-response-with-proxies) | who may keep a response: the client alone, every shared cache, or a CDN | [`Sharing`][pashe.web.Sharing] | `private`, `public` |
| shared cache | an HTTP cache between the client and your service, such as a CDN or a proxy; not a `Cache` | | proxy cache |
| [CDN](integrations/http-caching/cdn/index.md) | a shared cache close to your users, which you purge by tag | | edge cache |
| purge | tell a CDN to remove the responses of a tag | [`Purger`][pashe.cdn.Purger] | invalidation (CDN) |

## Bytes

| Word | What it is | In code | Also called |
| --- | --- | --- | --- |
| [codec](concepts/cache/codecs/index.md) | how a result turns into bytes and back | [`Codec`][pashe.codecs.Codec] | serializer |
| [compressor](concepts/cache/compressors/index.md) | how those bytes shrink | [`Compressor`][pashe.compressors.Compressor] | |
| [cipher](concepts/cache/ciphers/index.md) | how they become unreadable to whoever reads the backend | [`Cipher`][pashe.ciphers.Cipher] | |

## Hooks

| Word | What it is | In code | Also called |
| --- | --- | --- | --- |
| [hook](concepts/hooks/index.md) | what a cache tells how it answered each call, and each error it worked around | [`Hook`][pashe.hooks.Hook] | listener, callback |
| event | what a hook hears: a call, an error, a rate limit, a read of a near cache, a breaker | [`CallEvent`][pashe.hooks.CallEvent], [`ErrorEvent`][pashe.hooks.ErrorEvent] | |
| operation | the step an error came from, such as a get or a load | [`Operation`][pashe.hooks.Operation] | |
