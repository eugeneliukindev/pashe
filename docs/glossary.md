# Glossary

The docs give each thing one word, and each word one thing. A word links to the page about it; "In code"
names what the API calls it, and "Also called" what other libraries and standards call it.

## Where it runs

[process](concepts.md#who-shares-what)
:   One running copy of your application, such as a worker of gunicorn. Also called: worker.

machine
:   A computer or a virtual machine that runs processes. Also called: host, node.

service
:   Your application as a whole: all its processes on all machines.

server
:   What a backend talks to: Redis or a server that speaks its protocol, Postgres, memcached; a gunicorn or a
    uvicorn is an ASGI or a WSGI server.

[sync, async](concepts.md#sync-and-async)
:   The two sides of pashe, for `def` and `async def` code: one API, awaited on the async side. In code:
    [`Cache`][pashe.Cache], [`AsyncCache`][pashe.AsyncCache].

[extra](installation.md#extras)
:   An optional part of pashe with its dependencies, such as `pashe[redis]`.

## A call

[cache](concepts/cache/index.md)
:   The object you decorate functions with, and the defaults of their options. In code: [`Cache`][pashe.Cache].

[function](concepts/cache/cached.md)
:   A function you decorate; once decorated, a cached function. In code: [`CachedFunction`][pashe.CachedFunction].
    Also called: memoized function.

call
:   One run of a cached function, with its arguments.

source
:   What the function asks: a database, an API, a slow computation. Also called: origin, upstream.

result
:   What the function returns.

load
:   A run of the function to get a result and store it. Also called: fetch, compute.

hit, miss
:   A call answered from an entry, or one that loads.

[status](concepts/hooks/index.md)
:   How a call was answered: a hit, a miss, a stale result, not found, the fallback. In code:
    [`CacheStatus`][pashe.hooks.CacheStatus].

[batch](concepts/cache/batch.md)
:   A function of many keys at once, which loads only the missing ones. In code:
    [`@cache.batch`][pashe.Cache.batch]. Also called: multi get.

## Entries and time

entry
:   What the backend stores under a key: a result or a value, with when it goes stale. Also called: item, record.

[key](concepts/cache/key.md)
:   The name of an entry, in three forms: the template of a function, the key of a call, and the key in the backend,
    which starts with the prefix. In code: [`key`][pashe.Cache.__call__(key)].

prefix
:   The start of every key a cache writes, so services that share a backend don't meet. In code:
    [`prefix`][pashe.Cache(prefix)]. Also called: namespace.

template
:   A key or a tag with argument names in braces, such as `"user:{user_id}"`.

digest
:   A short hash of an argument in a key, such as `{filters:blake2b}`, for a value with no stable text or one that
    mustn't show.

[ttl](concepts/cache/options/index.md#set-how-long-a-result-lives)
:   How long what is stored lives or is held: a result, a "not found", a lock. In code:
    [`ttl`][pashe.Cache.__call__(ttl)]. Also called: time to live, expiry.

fresh, stale
:   An entry within its `ttl`, or past it and still kept.

[stale window](concepts/cache/options/stale.md)
:   How long past its `ttl` a stale result still answers, one for each case of `Stale`; always two words. In code:
    [`Stale`][pashe.options.Stale]. Also called: grace (Varnish), `stale-while-revalidate`, `stale-if-error` (RFC
    5861).

lifetime
:   How long an entry stays in the backend: its `ttl`, then its longest stale window.

expire
:   What an entry does when its `ttl` ends: it turns stale, or goes when no stale window keeps it.

## Changing what is stored

[tag](concepts/cache/tags.md)
:   A name for a group of results, such as `"user:1"`. In code: [`tags`][pashe.Cache.__call__(tags)]. Also called:
    dependency, label.

own tags
:   The two tags pashe gives every entry, of its function and of its cache, so `invalidate_all` needs no scan; they
    start with `__`.

invalidate
:   Make results misses at once, so the next calls load; their entries stay until their `ttl` ends. In code:
    [`invalidate_tags`][pashe.Cache.invalidate_tags]. Also called: bust, evict.

hard, soft
:   How an invalidation leaves a result: a miss, or stale from the moment of the invalidation. In code:
    [`Invalidation`][pashe.options.Invalidation]. Also called: soft purge.

delete
:   Remove an entry from the backend now. In code: [`delete_all`][pashe.Cache.delete_all].

refresh
:   A load that replaces a stored result, now or in the background. In code:
    [`refresh`][pashe.CachedFunction.refresh]. Also called: revalidate.

[value](concepts/cache/values.md)
:   What your code stores under a key of its own; what a function returns is a result. In code:
    [`values`][pashe.Cache.values].

## Sparing the source

[stampede](concepts/cache/options/stampede.md)
:   Many calls that miss one key at once and all ask the source. In code: [`Stampede`][pashe.options.Stampede]. Also
    called: dogpile, thundering herd, cache avalanche.

share loads
:   One load for every call of a key in a process. In code: [`share_loads`][pashe.options.Stampede(share_loads)].
    Also called: single flight, request coalescing.

early refresh
:   A refresh of a fresh result in the last seconds of its `ttl`, so a key read often never goes stale. In code:
    [`refresh_early`][pashe.options.Stampede(refresh_early)], [`XFetch`][pashe.options.XFetch]. Also called:
    probabilistic early expiration.

jitter
:   A random spread of `ttl`, so entries stored together don't expire together. In code:
    [`jitter`][pashe.options.Stampede(jitter)].

[load limits](concepts/cache/options/load.md)
:   How much loading may cost the source. In code: [`Load`][pashe.options.Load]. Also called: bulkhead.

[not found](concepts/cache/options/not-found.md)
:   An error of your function that means "there's no such data", stored for its own `ttl`. In code:
    [`NotFound`][pashe.options.NotFound]. Also called: negative caching.

[memo](concepts/memo.md)
:   The answers of one request kept in memory, so it reads each key once. In code: [`memo`][pashe.memo]. Also
    called: request cache.

## When things fail

[fallback](concepts/cache/fallback.md)
:   Where a cache stores what it loads while its backend fails. In code: [`Fallback`][pashe.options.Fallback].

[breaker](concepts/breakers/index.md)
:   What skips a server that's down, for a while; a backend or a bus takes one. In code:
    [`CircuitBreaker`][pashe.breakers.CircuitBreaker]. Also called: circuit breaker.

backoff
:   How long to wait before the next try, longer after each failure. In code: [`Backoff`][pashe.options.Backoff].

## Near cache

[near cache](concepts/backends/near-cache-backend/index.md)
:   Copies of hot entries in each process, in front of a shared backend. In code:
    [`NearCacheBackend`][pashe.backends.NearCacheBackend]. Also called: client-side cache, L1/L2.

local, shared
:   The memory of a near cache in this process, and the backend behind it. Also called: L1, L2.

copy
:   An entry a near cache keeps in the memory of one process.

[bus](concepts/backends/near-cache-backend/invalidation/index.md)
:   What tells the near cache in every process which keys changed. In code:
    [`bus`][pashe.backends.NearCacheBackend(bus)]. Also called: pub/sub channel.

invalidation
:   How near caches tell each other which keys changed, so each drops its copies; not `invalidate_tags`. Also
    called: invalidation messages (Redis).

publish, subscribe
:   Send the keys that changed over a bus, and receive them.

drop, clear
:   Remove the copy of one key, and remove every copy; only of copies, a result is invalidated.

## Locks and rate limits

[lock](concepts/locks.md)
:   A key in the backend that lets in one holder at a time, or `max_holders`. In code: [`Locks`][pashe.Locks]. Also
    called: mutex, semaphore.

holder
:   Whoever has taken a lock.

fence
:   The number of one hold of a lock, greater than that of every holder before; the storage refuses a write with a
    lower one. In code: [`fence`][pashe.locks.Lock.fence]. Also called: fencing token.

[rate limit](concepts/rate-limiter/index.md)
:   A count of calls per key and window that refuses those over it. In code: [`RateLimiter`][pashe.RateLimiter].
    Also called: throttling.

window
:   The span of time a rate limit counts calls in, such as a minute; never a stale window. In code:
    [`SlidingWindow`][pashe.limits.SlidingWindow], [`FixedWindow`][pashe.limits.FixedWindow].

[token bucket](concepts/rate-limiter/token-bucket.md)
:   A rate limit that keeps a pace and lets a burst through: a call takes tokens, which come back one at a time. In
    code: [`TokenBucket`][pashe.limits.TokenBucket]. Also called: GCRA.

## HTTP

[sharing](integrations/http-caching/cache-headers.md#share-a-response-with-proxies)
:   Who may keep a response: the client alone, every shared cache, or a CDN. In code:
    [`Sharing`][pashe.web.Sharing]. Also called: `private`, `public`.

shared cache
:   An HTTP cache between the client and your service, such as a CDN or a proxy; not a `Cache`. Also called: proxy
    cache.

[CDN](integrations/http-caching/cdn/index.md)
:   A shared cache close to your users, which you purge by tag. Also called: edge cache.

purge
:   Tell a CDN to remove the responses of a tag. In code: [`Purger`][pashe.cdn.Purger]. Also called: invalidation (CDN).

## Bytes

[codec](concepts/cache/codecs/index.md)
:   How a result turns into bytes and back. In code: [`Codec`][pashe.codecs.Codec]. Also called: serializer.

[compressor](concepts/cache/compressors/index.md)
:   How those bytes shrink. In code: [`Compressor`][pashe.compressors.Compressor].

[cipher](concepts/cache/ciphers/index.md)
:   How they become unreadable to whoever reads the backend. In code: [`Cipher`][pashe.ciphers.Cipher].

## Hooks

[hook](concepts/hooks/index.md)
:   What a cache tells how it answered each call, and each error it worked around. In code:
    [`Hook`][pashe.hooks.Hook]. Also called: listener, callback.

event
:   What a hook hears: a call, an error, a rate limit, a read of a near cache, a breaker. In code:
    [`CallEvent`][pashe.hooks.CallEvent], [`ErrorEvent`][pashe.hooks.ErrorEvent].

operation
:   The step an error came from, such as a get or a load. In code: [`Operation`][pashe.hooks.Operation].
