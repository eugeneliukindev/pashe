# What a call costs

Here's what each operation asks of the backend. Over Redis, every call below takes one round
trip. The conditional ones, such as "delete if equal" and an increment that sets a TTL, are Lua
scripts that run in one round trip. pashe's tests count these calls, so the tables stay true.

## A cached call

| Call | Calls to the backend | Round trips |
| --- | --- | --- |
| a hit | one `MGET` of the entry and its tags' counters | 1 |
| a miss | `MGET`, then `SET` after the load; for each new tag of yours, a `SET NX` and an `EXPIRE` of its counter | 2, and 2 per new tag |
| a miss under `Stampede(lock_for=...)` | `MGET`, `SET NX` of the lock, `MGET` once it holds the lock, `SET`, the release | 5, and 2 per new tag |
| a stale result under `Stale(while_revalidate=...)` | `MGET`; in the background, `SET NX` of the lock, `SET`, the release | 1 for the call, 3 in the background |
| `get` or `delete` of a result | `MGET` or `DEL` | 1 |
| `set` of a result | `MGET` of its tags' counters, then `SET` | 2 |
| a call inside `no_cache()` | `MGET` of its tags' counters, then `SET` | 2 |

One read in a thousand takes one more call, an `EXPIRE` of the counter of one of its tags.

Inside `pashe.memo()`, a second call of a key in the block costs nothing: it's answered from
memory. A lookup costs one round trip, with or without tags of yours: the tags' counters come in the same
`MGET` as the entry. Every entry has two tags even with no `tags=`: those of its function and of
the cache, which `invalidate_all` counts on. Their counters are new only on the first miss of a
function, and of the cache.

A load that waits under `lock_for` checks the lock again after 10 ms. Then it waits twice as long
each time, up to half a second or a tenth of the lock's TTL.

On a Redis Cluster, the keys of one call can live on different nodes. `MGET` then goes out as one
call per node, all at once, and a batch's `set_many` as one pipeline per node.

## Values

Each value of [`cache.values(...)`](../guides/caching/values.md) carries its tags and its own
tags, so a read is one `MGET` with their counters, as a call of a cached function is.

| Call | Calls to the backend | Round trips |
| --- | --- | --- |
| `get_or_load` | as a call of a cached function: a hit, or a miss and its `SET` | 1 or 2 |
| `get`, `get_many` | one `MGET` of the entries and their tags' counters | 1 |
| `set` | `MGET` of the tags' counters, then `SET` | 2 |
| `touch` | `MGET` of the entry, then a `set` | 3 |
| `set_many` | `MGET` of the tags' counters, then one pipeline of `SET`s | 2 |
| `add` | `MGET` of the tags' counters, then `SET NX`; if a dead entry holds the key, `GET`, `DEL` if equal, and `SET NX` again, three tries at most | 2, up to 10 |
| `delete`, `delete_many` | one `DEL`; a batch on memcached, one after another on SQLite | 1 |
| `invalidate_all` | `SET NX` and `INCRBY` of the counter of its name | 2 |

## Tags and batches

| Call | Round trips |
| --- | --- |
| `invalidate_tags` | 2 per tag: `SET NX` of the counter, then `INCRBY` |
| `invalidate_all`, of a function or of the cache | 2, as one tag |
| `delete_all` | one `SCAN` per 1000 keys of the backend, and one `UNLINK` per 1000 keys it removes |
| a batch | one `MGET` of every item and their tags' counters, then one `SET` per loaded item, in one pipeline |
| `get` of a batch | one `MGET` of every item and their tags' counters |
| `set` of a batch | 2: `MGET` of the tags' counters, then one `SET` per item, in one pipeline |
| `refresh` of a batch | 2: `MGET` of every item and their tags' counters, then one `SET` per item, in one pipeline; 1 more, a `DEL`, when the function leaves items out |
| `delete` of a batch | 1: one `DEL`; on memcached and SQLite, as `delete_many` of values |

## Locks and rate limits

| Call | Round trips |
| --- | --- |
| `try_lock` | 1: `SET NX` |
| `with locks.lock(...)` | 2: `SET NX`, then the release; one more every third of the TTL while the block runs |
| `try_lock` or `lock` with `max_holders=N` | 1 `SET NX` when a slot is free, up to N when the others are taken: it tries them one by one |
| `count` over a `SlidingWindow` | 2: the increment of the current window and the read of the last one; a refused call takes 1 more, to undo its count |
| `count` over a `FixedWindow` | 2: the increment, then the time left; the call that starts a ban takes 1 more |

## Near cache

| Call | Round trips |
| --- | --- |
| a read that its copy answers | 0 |
| a read that makes a copy | 1 to the shared backend |
| a write | the write, plus one `PUBLISH` with `RedisPubSubBus`, or `SPUBLISH` when sharded |

## What an entry takes

An entry is its key, with the cache's prefix, plus a 24-byte header, 8 bytes per tag and the
codec's payload. Each tag is one more key with a counter, shared by every entry with that tag.
[What is in Redis](storage.md) shows each byte and each key.
