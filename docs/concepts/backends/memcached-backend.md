# Memcached

[`MemcachedBackend`][pashe.backends.MemcachedBackend] stores entries in memcached 1.6.13 or later.
pashe speaks memcached's protocol itself, so you need no extra and no client library.

## Basic usage

Give it the address of the server:

=== "Sync"

    ```python hl_lines="1-2 4"
    --8<-- "backends/memcached_sync.py"
    ```

=== "Async"

    ```python hl_lines="1-2 4"
    --8<-- "backends/memcached_async.py"
    ```

## How it works

Every process that uses the same memcached shares the entries, tags, locks and rate limits. The backend opens its
connections at the first call and closes them when you close the cache.

!!! warning "A full memcached drops locks and rate limit counts"

    When memcached is full, it evicts the least recently used entries, and locks and counts with them. A lock that
    disappears lets a second holder in, and a count that disappears lets more calls through. Give memcached enough
    memory for them, or put locks and rate limits on Redis.

## Connect to the server

[`host`][pashe.backends.MemcachedBackend(host)] is the server. The address is one server: pashe doesn't spread keys
over several. [`port`][pashe.backends.MemcachedBackend(port)] is its port.

## Bound the wait

A call waits up to [`timeout`][pashe.backends.MemcachedBackend(timeout)], 1 second by default, then raises
`BackendError`, so a fallback or a [breaker](../breakers/circuit-breaker.md) can step in. A value bigger than memcached
takes, 1 MB unless it runs with `-I`, raises `EntryTooLargeError` instead: memcached is up, so the breaker doesn't count
it, and a cached function answers with the value and tells `on_error`.

## Skip a dead server

[`breaker`][pashe.backends.MemcachedBackend(breaker)] skips a server that's down: see
[CircuitBreaker](../breakers/circuit-breaker.md).

## Delete all entries

memcached finds no keys by how they start, so [`delete_all`][pashe.backends.MemcachedBackend.delete_all] lists every
key of the server with `lru_crawler metadump hash`, the way `memcached-tool keys` does, and deletes those that match,
1000 in a round trip:

- it reads every key of the server, those of other applications too: a call takes as long as the server is big;
- a key written meanwhile may stay or go, as with `SCAN` of Redis;
- the server runs one such walk at a time: a call waits up to 5 seconds for another one to end;
- a server run with `-o no_lru_crawler`, or one that refuses the command, raises `BackendError`.

!!! tip "Need the entries gone at once, and no space back?"

    [`invalidate_all`](../cache/cached.md#remove-a-wrong-result) costs one write.

## Round TTLs up to seconds

memcached stores TTLs in whole seconds, so pashe rounds a TTL up: `ttl=0.5` lives for 1 second.

??? info "Why 1.6.13, and how keys are stored"

    pashe needs a few things memcached's classic commands can't do: delete a key only if it still holds a value, read
    how long a key has left, and count below zero. memcached's meta commands give the first two, and pashe counts on its
    own under a CAS token. Before 1.6.13, a delete under a CAS token always fails.

    A key goes as base64. One longer than 186 bytes, which base64 makes past the 250 memcached takes, goes in as its
    first 153 bytes and a digest of the whole, so any key works and its start stays readable.

## Near cache

memcached has no pub/sub, so it can't carry the bus of a [near cache](near-cache-backend/index.md): take one over
another server, such as [`AsyncNATSBus`](near-cache-backend/invalidation/nats-bus.md). Without a bus, after another
process writes a key, your copy of it is returned for up to [`local_ttl`][pashe.backends.NearCacheBackend(local_ttl)].
