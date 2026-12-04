# How it works

Ten minutes here explain everything else: what happens when you call a cached function, how long its
result answers, how you change it, and who shares it. Each section links to the guide with the details.

## The problem

A function asks a database, and the same question comes a thousand times a minute. The answer rarely
changes, and each time you wait for it and the database works for it. A cache stores the answer, so the
question is asked once.

That brings three questions of its own, and pashe is about them:

1. **How old may an answer be?** Nobody tells the cache that a row changed. You set a time, and say what
   happens when it's over: [Freshness](#freshness).
2. **How do I invalidate an answer that's wrong?** The one you know, or every one about a user:
   [Changing what is stored](#changing-what-is-stored).
3. **What if something fails?** Many callers at once, a source that's down, a cache that's down:
   [When things go wrong](#when-things-go-wrong).

## The parts

```mermaid
---
config:
  sequence:
    mirrorActors: false
---
sequenceDiagram
    participant code as your code
    participant cache@{ "type": "collections" }
    participant db@{ "type": "database", "alias": "database" }
    code->>cache: get_user(1)
    cache->>db: SELECT
    db-->>cache: Ada
    cache-->>code: Ada
    code->>cache: 1 s, get_user(1)
    cache-->>code: Ada
```

Time goes down. The second call, a second later, stops at the cache: it asked no database.

- The **source** is what your function asks: a database, an API, a slow computation.
- A **cached function** is yours, under [`@cache(...)`](concepts/cache/cached.md). You call it as before.
- The **key** names one answer: `get_user(1)` is under `user:1`.
- The **entry** is what is stored under a key: the result, and until when it's fresh.
- The **backend** is where entries live: the memory of the process, a file, Redis.
- The **cache** joins them: `cache = Cache(backend)`.

A result is stored as bytes. A [codec](concepts/cache/codecs/index.md) makes them, and builds the result back by
the return annotation of your function. So a hit gives you the same type as a miss.

### Functions and values

Most data can be computed again: you have a function for it. Some can't: a session, a one-time code. So a
cache stores two kinds of things:

| You have | Use | When nothing is stored |
| --- | --- | --- |
| a function that computes the data | [`@cache(...)`](concepts/cache/cached.md) | the function runs |
| a function that loads many items at once | [`@cache.batch(...)`](concepts/cache/batch.md) | it runs for the missing items |
| data your code writes | [`cache.values(...)`](concepts/cache/values.md) | you get `None` |
| a key and a load, but no function | [`cache.values(...).get_or_load`](concepts/cache/values.md#load-a-value-on-a-miss) | the load runs |

## Keys

Two calls share an entry when their keys are equal, and only then. The [key](concepts/cache/key.md) is a template
over the arguments:

| Template | Call | Key |
| --- | --- | --- |
| `key="user:{user_id}"` | `get_user(1)` | `user:1` |
| `key="team:{team_id}:{order}"` | `list_team(7, "name")` | `team:7:name` |
| `key="orders:{email:hmac}"` | `list_orders("ada@example.com")` | `orders:44de8e87...`, a hash |
| none | `get_user(1)` | `app.users.get_user:user_id=1` |

!!! warning "A key names everything the result depends on"

    With `key="orders"` on `list_orders(email)`, the second customer gets the first one's orders.

Each cache has a `prefix`, such as `shop:`, so several services can share one Redis.

## Freshness

A result is **fresh** for its [`ttl`](concepts/cache/options/index.md#set-how-long-a-result-lives), and answers. Then it's **stale**: it may be wrong.
By default a stale result is gone, and the next call loads again and waits.

Often an old answer is better than waiting, or than an error. [`Stale`](concepts/cache/options/stale.md) lets a stale
result answer a while longer, each stale window in its own case. With
`@cache(ttl=60, stale=Stale(while_revalidate=30, if_error=600))`, one call of a result stored at
0 s gets:

| 0 - 60 s | 60 - 90 s | 90 - 660 s | after 660 s |
| --- | --- | --- | --- |
| `ttl=60` | `while_revalidate=30` | `stale_for=600` | |
| The result is fresh, and answers. | It is stale, and answers at once. | The call waits for a load. If it fails, the stale result answers. | The call waits for a load. If it fails, the call raises. |
| No query. | A query in the background. | A query before the answer. | A query before the answer. |

### Every answer a call can get

What a call gets has a name, the same in hooks, in metrics and under the examples of these docs:

| Status | What was found | What the call gets | Who waits |
| --- | --- | --- | --- |
| `HIT` | a fresh result | it | nobody |
| `MISS` | nothing it may answer with | what the function returns, now stored | the caller |
| `STALE_WHILE_REVALIDATE` | a stale result in `while_revalidate` | it, and a refresh runs behind | nobody |
| `STALE_IF_SLOW` | a stale result in `if_slow`, and the load takes long | it, and the load goes on | the caller, for its `after` |
| `STALE_IF_ERROR` | a stale result in `if_error`, and the load failed | it instead of the error | the caller |
| `NOT_FOUND` | "there's no such data", stored by [`NotFound`](concepts/cache/options/not-found.md) | `NotFoundError` | nobody |
| `FALLBACK` | the backend is down, and the [fallback](concepts/cache/fallback.md) has a result | it | the caller, for the backend to fail |

pashe decides in this order:

```mermaid
flowchart TD
    call([a call]) --> entry{an entry whose tags weren't invalidated?}
    entry -- no --> load[run the function: callers of the key share it]
    entry -- yes --> fresh{fresh?}
    fresh -- yes --> hit([HIT, or NOT_FOUND])
    fresh -- no --> swr{within while_revalidate?}
    swr -- yes --> stale([STALE_WHILE_REVALIDATE, and a refresh behind])
    swr -- no --> load
    load --> ok{returned in time?}
    ok -- yes --> miss([store it: MISS])
    ok -- "no: slow or raised" --> window{a stale window answers?}
    window -- yes --> old([STALE_IF_SLOW or STALE_IF_ERROR])
    window -- no --> error([the error is yours])
```

1. Is there an entry of this key, whose tags weren't invalidated? If not, go to 4.
2. Is it fresh? Answer: `HIT`, or `NOT_FOUND`.
3. Is it stale, within `while_revalidate`? Answer, and refresh behind.
4. Run the function. Other callers of the key wait for this one load.
5. It returns: store and answer, `MISS`. It's slow or raises: a stale window may answer instead. Else the
   error is yours.

## Changing what is stored

The data changed. There are three ways to tell the cache, and they differ in what you have to know:

| You know | Call | What happens to the entry |
| --- | --- | --- |
| the new result | [`get_user.set(user, 1)`](concepts/cache/cached.md#how-it-works) | replaced |
| which call is wrong | [`get_user.delete(1)`](concepts/cache/cached.md#how-it-works) | removed |
| what changed, not which results show it | [`cache.invalidate_tags("user:1")`](concepts/cache/tags.md#basic-usage) | stays, and answers no more |

### Tags

One change makes many results wrong: the user, the team's list, the page of orders. You can't name all their
keys, so you name what they're about. That's a tag:

=== "Sync"

    ```python hl_lines="4-5 31 34 40 47"
    --8<-- "concepts/tags_sync.py"

    --8<-- "concepts/tags_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-7 34 37 43 50"
    --8<-- "concepts/tags_async.py"

    --8<-- "concepts/tags_async.use"
    ```

How does one call invalidate a million entries? It doesn't touch them. A tag has a **version**, a random value in the
backend. An entry remembers the versions it was stored under. An invalidation writes another version:

| Step | The tag `user:1` | The entry `user:1` | A call |
| --- | --- | --- | --- |
| stored | `4109aa4d` | Ada, under `4109aa4d` | |
| read | `4109aa4d`, the same | `4109aa4d` | `HIT` |
| `invalidate_tags` | `b27e01c9` | Ada, under `4109aa4d` | |
| read | `b27e01c9`, another | `4109aa4d` | `MISS`: it loads |

The versions are read together with the entry, in one call to the backend. So a tag costs the same for one
entry and for a million, and an invalidation reaches every process at once. The old entries go when their time
ends.

## When things go wrong

### Many callers at once

A popular entry ends, and a thousand callers miss in the same moment. That's a
[stampede](concepts/cache/options/stampede.md), and the source gets a thousand equal queries. pashe makes it one:

- In a process, callers of one key share one load. It's on by default.
- Across processes, `Stampede(lock_ttl=...)` takes a lock in the backend: one loads, the others wait and read
  what it stored.
- `Stampede(refresh_early=...)` reloads before the end, so nobody misses at all.

[`Load`](concepts/cache/options/load.md) limits how many loads of different keys run at once.

### The source fails

Without a stale window, its error reaches the caller. With `Stale(if_error=...)`, the last result answers.
"There's no such user" isn't a failure: [`NotFound`](concepts/cache/options/not-found.md) stores it as an answer.

### The backend fails

A call of a cached function never fails because of the cache. It runs the function, and the error goes to the
[hooks](concepts/hooks/index.md).

!!! warning "Give every cache a hook"

    Without one, a backend that is down goes unnoticed: calls still answer, from the source.

But then every call reaches the source. A [`Fallback`](concepts/cache/fallback.md) keeps results in memory meanwhile,
and a [`CircuitBreaker`](concepts/breakers/circuit-breaker.md) stops waiting for a backend that's down.

!!! note

    What you do by hand is different: `set`, `delete` and `invalidate_tags` raise `BackendError`, as you have to know.

## Who shares what

A process has its own memory, and a service runs many. So ask of everything: where does it live?

```mermaid
flowchart TB
    subgraph m1 [machine 1]
        p1["process 1<br>MemoryBackend<br>shared loads"]
        p2["process 2<br>MemoryBackend<br>shared loads"]
        sqlite[("SQLiteBackend<br>a file of the machine")]
    end
    subgraph m2 [machine 2]
        p3["process 3<br>MemoryBackend<br>shared loads"]
    end
    redis[("RedisBackend<br>every machine")]
    p1 --- sqlite
    p2 --- sqlite
    p1 --- redis
    p2 --- redis
    p3 --- redis
```

What lives in the backend is shared by every process over it, and what lives in the cache is of one process. So over
`MemoryBackend` an invalidation in one process isn't seen in another, and over `RedisBackend` it is.
[Which processes share it](concepts/backends/index.md#which-processes-share-it) shows one program over three backends.

### Where each feature works

Each cell tells you which processes share a feature:

| Feature | Lives in | Over Redis, Valkey or Postgres | Over SQLite | Over memory |
| --- | --- | --- | --- | --- |
| cached results | the backend | all machines | one machine | one process |
| tags and `invalidate_tags` | the backend | all machines | one machine | one process |
| `invalidate_all` and `delete_all` | the backend | all machines | one machine | one process |
| `Locks`: `lock`, `try_lock` and `@locked` | the backend | all machines | one machine | one process |
| `RateLimiter`: `count` and `@limited` | the backend | all machines | one machine | one process |
| `Stampede.lock_ttl` | the backend | all machines | one machine | one process, `share_loads` is cheaper |
| `Stampede.refresh_early` | the backend | all machines | one machine | one process |
| `Stampede.jitter` and `NotFound` | the backend | all machines | one machine | one process |
| `Stampede.share_loads` | the cache | one process | one process | one process |
| `Load.max_at_once` and `Load.timeout` | the cache | one process | one process | one process |
| `pashe.memo()` | the block | one request | one request | one request |
| the copies of a near cache | the near cache, in each process | one process | one process | one process |
| a `Fallback` | its own backend | one process | one process | one process |

A [near cache](concepts/backends/near-cache-backend/index.md) stores copies of hot entries in each process, in front of
Redis. With a [bus](concepts/backends/near-cache-backend/invalidation/index.md) it tells the others when a key changed.

## Types

The return annotation says what a stored result comes back as. pashe checks it when you decorate: a type the codec
can't rebuild is refused then, not at the first hit.

The entry remembers the shape of the type. After a deploy that adds a field, old entries are misses: they're never
read into the wrong shape, and you have nothing to invalidate.

## Sync and async

`Cache` is for `def`, `AsyncCache` for `async def`. Everything has the same name on both sides, and on the async one
you `await` it. A decorator refuses a function of the other side, so you can't mix them by mistake.

## The whole picture

Every part on one diagram, from your call to the bytes in Redis, is in [Architecture](deep-dive/architecture.md).
