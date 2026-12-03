# Options

```python
from pashe.options import Fallback, Load, NotFound, Stale, Stampede, Store
```

`@cache(...)` takes its options in five groups, from `pashe.options`. Give one to `Cache(...)`, and it is the default
of every function of the cache; give one to `@cache(...)`, and it replaces the cache's for that function, as a whole.

## Five groups

The decorator takes them in this order:

=== "Sync"

    ```python hl_lines="38-42"
    --8<-- "options/groups_sync.py"

    --8<-- "options/groups_sync.use"
    ```

=== "Async"

    ```python hl_lines="41-45"
    --8<-- "options/groups_async.py"

    --8<-- "options/groups_async.use"
    ```

Each group is optional: one you leave out takes its defaults. Every duration is seconds, or a
`timedelta`.

| Group | It answers | Page |
| --- | --- | --- |
| [`Stale`][pashe.options.Stale] | the source is slow or down: can an old result answer? | [Stale](stale.md) |
| [`Stampede`][pashe.options.Stampede] | many callers miss one key at once: who loads it? | [Stampede](stampede.md) |
| [`Load`][pashe.options.Load] | how many loads may run at once, and for how long? | [Load](load.md) |
| [`Store`][pashe.options.Store] | which results are worth storing? | [Store](store.md) |
| [`NotFound`][pashe.options.NotFound] | "there's no such user": should that be cached too? | [NotFound](not-found.md) |

## Where each option goes

| Option | `Cache(...)` | `@cache(...)` | `@cache.batch(...)` | `cache.values(...)` |
| --- | --- | --- | --- | --- |
| `ttl` | default | yes | yes | yes |
| [`stale`](stale.md) | default | yes | yes | yes |
| [`stampede`](stampede.md) | default | yes | yes, without `share_loads` | yes |
| [`load`](load.md) | default | yes | yes | yes |
| [`store`](store.md) | default | yes | yes | yes |
| [`not_found`](not-found.md) | default | yes | no | yes |
| `codec`, `compressor`, `cipher` | default | yes | yes | yes |
| [`fallback`](../fallback.md) | yes | no | no | no |

"default" is the one of every function that gives none; "yes" replaces it for one function.

### Order in a group

Inside a group, the options go the same way: from what protects one process to what protects
them all.

### How a group checks its options

A group checks its options when you create it, and raises `InvalidOptionsError` for
options that can't work together. So a mistake fails at import, not at the first call.

## Choosing an option

### Allow old results

| You have | Use | See |
| --- | --- | --- |
| a result that may be a little old, and calls that must be fast | `Stale(while_revalidate=...)`: calls get the old result at once while one call refreshes | [`while_revalidate`](stale.md#while_revalidate) |
| a source that fails now and then | `Stale(if_error=IfError(...))`: calls get the old result instead of its errors | [`if_error`](stale.md#if_error) |
| a source that's sometimes slow, and a deadline | `Stale(if_slow=IfSlow(...))`: calls get the old result while the slow load goes on | [`if_slow`](stale.md#if_slow) |
| a hot key that nobody should ever see stale | `Stampede(refresh_early=...)`: it refreshes in the last seconds of its TTL | [`refresh_early`](stampede.md#refresh_early) |
| a TTL that depends on the result, such as a token | `ttl=` a function of the result | [Function of the result](../cached.md#ttl-from-the-result) |
| results not worth storing, such as an order not done yet | `Store(when=...)` or `Store(slower_than=...)` | [Storing only some results](store.md) |
| a hot key whose best moment to refresh you don't know | `Stampede(refresh_early=XFetch())`: it picks the moment from how long the load took | [`XFetch`](stampede.md#xfetch) |

To invalidate results when the data changes, see
[Writing and invalidating a result](../cached.md#choosing-a-method).

### Choosing a refresh

| Option | When it acts | What a call gets |
| --- | --- | --- |
| `Stampede(refresh_early=10)` | in the last 10 seconds of the `ttl` | a fresh result, and a refresh runs |
| `Stampede(refresh_early=XFetch())` | before the end of the `ttl`, by chance | a fresh result, and one call refreshes |
| [`Stale(while_revalidate=30)`](stale.md#while_revalidate) | in the 30 seconds after the `ttl` | a stale result, and a refresh runs |
| `Stampede(jitter=0.1)` | when the entry is stored | nothing different: its `ttl` is up to 10% shorter or longer |

### Protect the source

| You have | Use | See |
| --- | --- | --- |
| calls of the same key at once, in one process | nothing: `Stampede(share_loads=True)` is the default | [`share_loads`](stampede.md#share_loads) |
| an expensive load, and many processes that miss the key at once | `Stampede(lock_ttl=...)`: one process loads, the others wait and take its result | [`lock_ttl`](stampede.md#lock_ttl) |
| a source that takes only so many loads at once | `Load(max_at_once=...)` | [`max_at_once`](load.md#basic-usage) |
| a source that may hang, and a call that must end | `Load(timeout=...)`, on `AsyncCache` | [`timeout`](load.md#timeout) |
| a request that reads the same keys in several places | `with pashe.memo():` around it | [memo and no_cache](../../memo.md) |
| many entries stored at once, such as after a deploy | `Stampede(jitter=0.1)`, so they don't expire together | [`jitter`](stampede.md#jitter) |
| the same "not found" asked for again and again, such as for unknown ids | `NotFound(..., on=UserNotFoundError)` | [`NotFound`](not-found.md) |

### Run less at once

| What | Who waits | For what | Where it works |
| --- | --- | --- | --- |
| `Stampede(share_loads=True)` | callers of one key | the one load of that key, and they take its result | one process |
| `Stampede(lock_ttl=30)` | callers of one key | the one load of that key, and they take its result, across processes | every process of the backend |
| `Load(max_at_once=10)` | loads of any keys of one function | a free place, then each loads its own | one process |
| `@locks.locked(ttl=10)` | calls of a function, cached or not | the lock, then each does its own work | every process of the backend |

## Share a group

A group is a frozen value. Create one, such as `SLOW_API = Stale(if_error=600)`, and give it
to every function that calls that API.
