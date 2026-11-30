# Core concepts

This page shows how pashe works, in a few minutes of reading. The [Glossary](glossary.md) gives
each thing one word.

## What pashe offers

A cache keeps data in two ways, and one way drops it:

```mermaid
flowchart TD
    cache(["cache = Cache(backend)"]) --> functions & values
    subgraph functions["1. Functions: compute it for me"]
        cached["@cache(...)<br>the result of a call"]
        batch["@cache.batch(...)<br>the results of many items at once"]
    end
    subgraph values["2. Values: keep it for me"]
        keyed["cache.values(...)<br>what you write by a key of yours"]
    end
    functions & values --> invalidation
    subgraph invalidation["3. Invalidation: drop it, in both at once"]
        tags["cache.invalidate_tags(...)<br>by a tag, now"]
        writes["@cache.invalidates(...)<br>by a tag, after a write"]
        all["cache.invalidate_all()<br>everything"]
    end
    classDef fromCache fill:#f7b500,color:#000000,stroke:#c98f00
    classDef fromSource fill:#2b5b84,color:#ffffff,stroke:#1f4466
    class keyed,tags,writes,all fromCache
    class cached,batch fromSource
    style functions fill:#2b5b8424,stroke:#2b5b84
    style values fill:#f7b5002e,stroke:#c98f00
    style invalidation fill:#f7b5002e,stroke:#c98f00
```

A decorator is for a function, an object is for keys. Here's what to take:

| You have | Take | On a miss |
| --- | --- | --- |
| a function that can compute the data again | [`@cache(...)`](guides/caching/decorator.md) | the function runs |
| a function that loads many items at once | [`@cache.batch(...)`](guides/caching/batches.md) | it runs for the missing items |
| data your code writes, such as a session or a one-time code | [`cache.values(...)`](guides/caching/values.md) | `None` |
| a key and a load, but no function to decorate | [`cache.values(...).get_or_load`](guides/caching/values.md#loading-on-a-miss) | the load runs |
| a request that reads the same keys in several places | [`pashe.memo()`](guides/caching/memo.md) around it | the cached function answers |
| data that changed | [`cache.invalidate_tags(...)`](guides/invalidation/tags.md), or [`@cache.invalidates(...)`](guides/invalidation/writes.md) on the function that changes it | |

Functions and values share their tags: one `invalidate_tags("user:1")` drops both what
`@cache(...)` stored with that tag and what `cache.values(...)` did.

## How a cached call is answered

Each time you call a cached function, pashe reads its entry and decides how to answer:

```mermaid
flowchart TD
    call(["call"]) --> read{"entry?"}
    read -- "fresh" --> hit["answer with it: HIT"]
    read -- "stale, inside a window" --> stale["answer with it, refresh in the background"]
    read -- "missing or past every window" --> load["run the function"]
    load -- "result" --> store["store it: MISS"]
    load -- "an error of Stale.if_error or Negative.on" --> old["an old result, or a cached not found"]
    classDef fromCache fill:#f7b500,color:#000000,stroke:#c98f00
    classDef fromSource fill:#2b5b84,color:#ffffff,stroke:#1f4466
    class hit,stale,old fromCache
    class load,store fromSource
```

A result is **fresh** for its `ttl`. After that it's **stale**. The stale windows of `Stale`
(`while_revalidate`, `if_error` and `if_slow`) let the call return it for a while longer, each in
its own case. Once every window has passed, the entry is gone, and the call loads.

## The life of an entry

An entry goes through the same states whoever reads it. Here's one of `@cache(ttl=60,
stale=Stale(while_revalidate=30))`:

<div class="pashe-timeline">
<div class="pashe-timeline__fresh" style="flex: 60" data-start="0"><b>fresh</b><br>it answers</div>
<div class="pashe-timeline__stale" style="flex: 30" data-start="60 s"><b>stale</b><br>it answers, and a refresh runs</div>
<div class="pashe-timeline__source" data-start="90 s"><b>gone</b><br>a call is a miss, and loads</div>
</div>

You can end it earlier, at any moment:

| Word | What it is |
| --- | --- |
| fresh | within its `ttl`: a call answers with it |
| stale | past its `ttl`, within a window of `Stale`: a call may still answer with it |
| expired | past its `ttl`: stale if `Stale` keeps it, or gone |
| a miss | a call that found nothing it may answer with, so it loads |
| invalidated, hard | still in the backend, and never answers again: a call is a miss |
| invalidated, soft | stale from this moment, whatever its `ttl` |
| deleted | removed from the backend now |

[Writing and dropping a result](guides/caching/writing.md) shows the call for each.

## How a call tells what it did

The cache's hooks hear how each call was answered: `on_call` gets a `CacheStatus`, one of `HIT`,
`MISS`, `STALE_WHILE_REVALIDATE`, `STALE_IF_ERROR`, `STALE_IF_SLOW`, `NOT_FOUND` or `FALLBACK`.

## Keys

A call's key is a template over the arguments by name, such as `"user:{user_id}"`. Without a
template, pashe uses the function's qualified name and the `repr` of its arguments. Either way,
the key goes under the cache's `prefix`.

Each part of a key has to read the same in every process. That holds for `str`, `int`, `float`,
`bool`, `None`, `date`, `time`, `datetime`, `UUID`, `Decimal` and enums of those. For any other
value, use a digest, such as `{filters:blake2b}`. [`key`](guides/caching/keys.md) shows how to
build each case.

## Types

A stored result decodes to the function's return annotation. The entry also remembers the
shape of that type: its classes and fields. So when a deploy changes the type, old entries turn
into misses instead of decoding into the wrong shape.

## Tags

`invalidate_tags("users")` turns every result stored with the tag `users` into a miss, no matter
how many there are. It costs two calls to the backend and scans no keys.
[What is in Redis](deep-dive/storage.md#the-keys-of-the-cache) shows how.

## Where each feature works

A feature that lives in the backend works for every process that uses that backend. A feature
that lives in the cache works only in its own process. So the backend decides how far a lock, a
limit or a tag reaches. Over memory, for example, a lock keeps apart the threads and tasks of one
process, but not two machines.

[What to choose](guides/choosing.md#where-each-feature-works) lists where every feature lives.

In the diagrams of these docs, a box shows where something lives. Blue and green boxes are
processes, each with its own memory. The yellow box is Redis, which every process shares.

## Sync and async

Use `Cache` for `def` code over a sync backend, and `AsyncCache` for `async def` code over an
async one. The classes and methods are the same; on the async side you await them. If you
decorate a function of the other side, the decorator refuses it. Both sides behave the same.
