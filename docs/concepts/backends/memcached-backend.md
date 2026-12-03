# MemcachedBackend

[`MemcachedBackend`][pashe.backends.MemcachedBackend] stores entries in memcached 1.6.13 or later.
pashe speaks memcached's protocol itself, so you need no extra and no client library.

## Basic usage

Give it the address of the server:

=== "Sync"

    ```python hl_lines="2 4"
    --8<-- "backends/memcached_sync.py"
    ```

=== "Async"

    ```python hl_lines="2 4"
    --8<-- "backends/memcached_async.py"
    ```

## How it works

Every process that uses the same memcached shares the entries, tags, locks and rate limits. The
backend opens its connections at the first call and closes them when you close the cache.

## Parameters

### `host`

[`host`][pashe.backends.MemcachedBackend(host)] is the server. The address is one server: pashe doesn't spread keys
over several.

### `port`

[`port`][pashe.backends.MemcachedBackend(port)] is its port.

### `timeout`

A call
waits up to [`timeout`][pashe.backends.MemcachedBackend(timeout)], 1 second by default, then
raises `BackendError`, so a fallback or a [breaker](../breakers/circuit-breaker.md) can step in. A value bigger than memcached
takes, 1 MB unless it runs with `-I`, raises `EntryTooLargeError` instead: memcached is up, so the
breaker doesn't count it, and a cached function answers with the value and tells `on_error`.

### `breaker`

It skips a server that's down: see [CircuitBreaker](../breakers/circuit-breaker.md).

### `clock`

It tells the time. A test gives a clock of its own: see [Testing](../testing.md#clock).

## Eviction

When memcached is full, it evicts the least recently used entries. That's fine for a cached
result: the next call loads it again. But it evicts locks and rate limit counts too. A lock that
disappears lets a second holder in, and a count that disappears lets more calls through. Give
memcached enough memory for them, or put locks and rate limits on Redis.

## Protocol

pashe needs a few things memcached's classic commands can't do: delete a key only if it still holds
a value, read how long a key has left, and count below zero. memcached's meta commands give
the first two, and pashe counts on its own under a CAS token. That's why older memcached versions
don't work: before 1.6.13, a delete under a CAS token always fails.

### TTLs and keys

memcached stores TTLs in whole seconds, so pashe rounds a TTL up: `ttl=0.5` lives for 1 second. A
key goes as base64, and one longer than 186 bytes, which base64 makes past the 250 memcached takes,
goes in as a digest of itself, so any key works.

## Near cache

memcached has no pub/sub, so it can't carry the bus of a [near cache](near-cache-backend/index.md): take one over
another server, such as [`AsyncNATSBus`](near-cache-backend/invalidation/nats-bus.md). Without a bus, after another process writes a key,
your copy of it is returned for up to [`local_ttl`][pashe.backends.NearCacheBackend(local_ttl)].
