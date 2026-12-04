# Options

```python
from pashe.options import Fallback, Load, NotFound, Stale, Stampede, Store
```

A cache and its functions take the same options: `ttl`, the five groups of `pashe.options`, and the `codec`,
`compressor` and `cipher` of what they store. Give one to `Cache(...)`, and it is the default of every function of the
cache; give one to `@cache(...)`, `@cache.batch(...)` or `cache.values(...)`, and it replaces the cache's for that one,
as a whole: `@cache(stale=Stale(if_error=...))` has no `while_revalidate`, even when the cache's `Stale` has one.

## Basic usage

The decorator takes them in this order:

=== "Sync"

    ```python hl_lines="4-6 28 38-42"
    --8<-- "options/groups_sync.py"

    --8<-- "options/groups_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 31 41-45"
    --8<-- "options/groups_async.py"

    --8<-- "options/groups_async.use"
    ```

Each group is optional: one you leave out takes its defaults. Every duration is seconds, or a
`timedelta`.

## Set how long a result lives

[`ttl`][pashe.Cache.__call__(ttl)] is how long a result is fresh: seconds, a `timedelta`, or a function of the result. A
`Duration` in a signature is either of the first two, and every time of pashe is one.

=== "Sync"

    ```python hl_lines="4-5 27 30"
    --8<-- "caching_functions/ttl_sync.py"

    --8<-- "caching_functions/ttl_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-7 30 33"
    --8<-- "caching_functions/ttl_async.py"

    --8<-- "caching_functions/ttl_async.use"
    ```

!!! failure "Don't: leave out the ttl everywhere"

    ```python hl_lines="1-2 4 6"
    --8<-- "mistakes/no_ttl_wrong.py"

    --8<-- "mistakes/no_ttl_wrong.use"
    ```

    ```text
    InvalidOptionsError: ttl is given neither to the decorator nor to the cache: give one, such as ttl=60
    ```

!!! success "Do: give it to the function, or to the cache for every function"

    ```python hl_lines="1-2 4"
    --8<-- "mistakes/no_ttl_right.py"

    --8<-- "mistakes/no_ttl_right.use"
    ```

### Give every function one TTL

[`ttl`][pashe.Cache(ttl)] is the TTL of every function and values that give none. Without it, each gives its own.

```python
cache = Cache(backend, ttl=300, stale=Stale(while_revalidate=60))


@cache(key="user:{user_id}")  # 300 s, and 60 s stale while it refreshes
def get_user(user_id: int) -> User: ...


@cache(ttl=60, key="rate:{currency}")  # its own ttl, the stale window of the cache
def get_rate(currency: str) -> float: ...
```

### Take the TTL from the result

Sometimes the result itself says how long it's valid, as a token does. Then give `ttl` a function of the
result:

=== "Sync"

    ```python hl_lines="3-4 19 22"
    --8<-- "caching_functions/ttl_from_result_sync.py"

    --8<-- "caching_functions/ttl_from_result_sync.use"
    ```

=== "Async"

    ```python hl_lines="3-4 19 22"
    --8<-- "caching_functions/ttl_from_result_async.py"

    --8<-- "caching_functions/ttl_from_result_async.use"
    ```

!!! note "A negative TTL is an error"

    pashe doesn't store the result, and the error goes to `on_error`. To leave a result out on purpose, use
    [`Store(when=...)`](store.md#basic-usage).

## Pick a group for a problem

- [`Stale`][pashe.options.Stale]: the source is slow or down: can an old result answer? See [Stale](stale.md).
- [`Stampede`][pashe.options.Stampede]: many callers miss one key at once: who loads it? See [Stampede](stampede.md).
- [`Load`][pashe.options.Load]: how many loads may run at once, and for how long? See [Load](load.md).
- [`Store`][pashe.options.Store]: which results are worth storing? See [Store](store.md).
- [`NotFound`][pashe.options.NotFound]: "there's no such user": should that be cached too? See [NotFound](not-found.md).

## Store a function in its own format

[`codec`][pashe.Cache.__call__(codec)] is the format of this function's results, in place of the cache's. Each of
`codec`, `compressor` and `cipher` is taken on its own: the function's when it gives one, else the cache's.

A function that gives a `cipher` alone still has the codec and the compressor of the cache. `None` is the same as not
given; to switch off what the cache has, give `NoOpCompressor()` or `NoOpCipher()`. One cache may store JSON, pages as
they are and encrypted emails:

=== "Sync"

    ```python hl_lines="5-8 32 35 40 46"
    --8<-- "caching_functions/override_sync.py"

    --8<-- "caching_functions/override_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-10 35 38 43 49"
    --8<-- "caching_functions/override_async.py"

    --8<-- "caching_functions/override_async.use"
    ```

The types are checked by the codec of the function, as [Codecs](../codecs/index.md) tells.

!!! warning "A new codec starts empty"

    Change the codec of a function, and the results stored before are misses.

### Shrink the results of one function

[`compressor`][pashe.Cache.__call__(compressor)] shrinks this function's results, in place of the cache's, such as of
one huge report. `NoOpCompressor()` leaves them as they are, as [Compressors](../compressors/index.md) tells.

### Encrypt the results of one function

[`cipher`][pashe.Cache.__call__(cipher)] encrypts this function's results, in place of the cache's. `NoOpCipher()`
leaves them readable, as [Ciphers](../ciphers/index.md) tells.

!!! tip "A secret of every function belongs to the cache"

    A function is easy to forget. Give the cipher to the [cache][pashe.Cache(cipher)] when most of its results are personal,
    and to the functions when a few are.

## Share a group

A group is a frozen value. Create one, such as `SLOW_API = Stale(if_error=600)`, and give it
to every function that calls that API.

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

A group raises `InvalidOptionsError` when you create it with options that can't work together. So a mistake fails at
import, not at the first call.

## Choosing an option

### Allow old results

- A result may be a little old, and calls must be fast:
  [`Stale(while_revalidate=...)`](stale.md#answer-at-once-while-it-refreshes).
- A source fails now and then: [`Stale(if_error=IfError(...))`](stale.md#answer-while-the-source-is-down).
- A source is sometimes slow, and you have a deadline:
  [`Stale(if_slow=IfSlow(...))`](stale.md#answer-while-the-source-is-slow).
- Nobody should ever see a hot key stale: [`Stampede(refresh_early=...)`](stampede.md#refresh-before-the-ttl-ends).
- You don't know the best moment to refresh a hot key:
  [`Stampede(refresh_early=XFetch())`](stampede.md#let-pashe-pick-the-moment).
- The TTL depends on the result, such as a token: [`ttl=` a function of the result](#take-the-ttl-from-the-result).
- Some results aren't worth storing, such as an order not done yet: [`Store(when=...)`](store.md).

To invalidate results when the data changes, see [Choosing a method](../cached.md#choosing-a-method).

### Choosing a refresh

| Option | When it acts | What a call gets |
| --- | --- | --- |
| `Stampede(refresh_early=10)` | in the last 10 seconds of the `ttl` | a fresh result, and a refresh runs |
| `Stampede(refresh_early=XFetch())` | before the end of the `ttl`, by chance | a fresh result, and one call refreshes |
| [`Stale(while_revalidate=30)`](stale.md#answer-at-once-while-it-refreshes) | in the 30 seconds after the `ttl` | a stale result, and a refresh runs |
| `Stampede(jitter=0.1)` | when the entry is stored | nothing different: its `ttl` is up to 10% shorter or longer |

### Protect the source

- Calls of the same key at once, in one process: nothing, [`share_loads`](stampede.md#share-one-load-in-a-process) is
  on by default.
- An expensive load, and many processes that miss the key at once:
  [`Stampede(lock_ttl=...)`](stampede.md#share-one-load-across-processes).
- A source that takes only so many loads at once: [`Load(max_at_once=...)`](load.md#basic-usage).
- A source that may hang, and a call that must end: [`Load(timeout=...)`](load.md#stop-a-load-that-hangs), on
  `AsyncCache`.
- A request that reads the same keys in several places: [`with pashe.memo():`](../../memo.md) around it.
- Many entries stored at once, such as after a deploy: [`Stampede(jitter=0.1)`](stampede.md#spread-the-expiries).
- The same "not found" asked for again and again, such as for unknown ids: [`NotFound`](not-found.md).

### Run less at once

| What | Who waits | For what | Where it works |
| --- | --- | --- | --- |
| `Stampede(share_loads=True)` | callers of one key | the one load of that key, and they take its result | one process |
| `Stampede(lock_ttl=30)` | callers of one key | the one load of that key, and they take its result, across processes | every process of the backend |
| `Load(max_at_once=10)` | loads of any keys of one function | a free place, then each loads its own | one process |
| `@locks.locked(ttl=10)` | calls of a function, cached or not | the lock, then each does its own work | every process of the backend |
