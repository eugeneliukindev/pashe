# Options

You can cache a function now. Let's tune how it behaves. `@cache(...)` takes its options in
groups, from `pashe.options`, in this order:

```python
from typing import TypedDict

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import Load, Negative, Stale, Stampede, Store

cache = Cache(MemoryBackend())


class User(TypedDict):
    id: int
    name: str


@cache(
    ttl=60,
    stale=Stale(...),        # when an old result still answers
    stampede=Stampede(...),  # how the callers of a key share its loads
    load=Load(...),          # how much a load may cost the source
    store=Store(...),        # which results are stored
    negative=Negative(...),  # which errors are kept as answers
)
def get_user(user_id: int) -> User: ...
```

Each group is optional: one you leave out takes its defaults. Every duration is seconds, or a
`timedelta`.

| Group | It answers | Page |
| --- | --- | --- |
| [`Stale`][pashe.options.Stale] | the source is slow or down: can an old result answer? | [Stale](stale.md) |
| [`Stampede`][pashe.options.Stampede] | many callers miss one key at once: who loads it? | [Stampede](stampede.md) |
| [`Load`][pashe.options.Load] | how many loads may run at once, and for how long? | [Load](load.md) |
| [`Store`][pashe.options.Store] | which results are worth storing? | [Store](store.md) |
| [`Negative`][pashe.options.Negative] | "there's no such user": should that be cached too? | [Negative](negative.md) |

Inside a group, the options go the same way: from what protects one process to what protects
them all. A group checks its options when you create it, and raises `InvalidOptionsError` for
options that can't work together. So a mistake fails at import, not at the first call.

## Which to take

### A result that may be old

| You have | Take | See |
| --- | --- | --- |
| a result that may be a little old, and calls that must be fast | `Stale(while_revalidate=...)`: calls get the old result at once while one call refreshes | [Stale while revalidate](stale.md#stale-while-revalidate) |
| a source that fails now and then | `Stale(if_error=...)`: calls get the old result instead of its errors | [Stale if error](stale.md#stale-if-error) |
| a source that's sometimes slow, and a deadline | `Stale(if_slow=..., slow_after=...)`: calls get the old result while the slow load goes on | [Stale if slow](stale.md#stale-if-slow) |
| a hot key that nobody should ever see stale | `Stampede(refresh_early=...)`: it refreshes in the last seconds of its TTL | [Refresh before the TTL](stampede.md#refresh-before-the-ttl) |
| a TTL that depends on the result, such as a token | `ttl=` a function of the result | [TTL from the result](../caching/ttl.md#ttl-from-the-result) |
| results not worth keeping, such as an order not done yet | `Store(when=...)` or `Store(slower_than=...)` | [Storing only some results](store.md) |
| a hot key whose best window you don't know | `Stampede(refresh_early=XFetch())`: it picks the moment from how long the load took | [Refresh early by chance](stampede.md#refresh-early-by-chance) |

To drop results when the data changes, see
[Writing and dropping a result](../caching/writing.md#which-one-to-take).

### A source that must not drown

| You have | Take | See |
| --- | --- | --- |
| calls of the same key at once, in one process | nothing: `Stampede(share_loads=True)` is the default | [Sharing a load within a process](stampede.md#sharing-a-load-within-a-process) |
| an expensive load, and many processes that miss the key at once | `Stampede(lock_for=...)`: one process loads, the others wait and take its result | [Locking a load across processes](stampede.md#locking-a-load-across-processes) |
| a source that takes only so many loads at once | `Load(max_at_once=...)` | [Loads at once](load.md#loads-at-once) |
| a source that may hang, and a call that must end | `Load(timeout=...)`, on `AsyncCache` | [A load that hangs](load.md#a-load-that-hangs) |
| a request that reads the same keys in several places | `with pashe.memo():` around it | [One read per request](../caching/memo.md) |
| many entries stored at once, such as after a deploy | `Stampede(jitter=0.1)`, so they don't expire together | [Spreading out when entries expire](stampede.md#spreading-out-when-entries-expire) |
| the same "not found" asked for again and again, such as for unknown ids | `Negative(on=(UserNotFoundError,), ttl=...)` | [Negative caching](negative.md) |

### Four ways to run less at once

| What | Who waits | For what | Where it works |
| --- | --- | --- | --- |
| `Stampede(share_loads=True)` | callers of one key | the one load of that key, and they take its result | one process |
| `Stampede(lock_for=5)` | callers of one key | the same, across processes | every process of the backend |
| `Load(max_at_once=10)` | loads of any keys of one function | a free place, then each loads its own | one process |
| `@locks.locked(ttl=10)` | calls of a function, cached or not | the lock, then each does its own work | every process of the backend |

!!! tip "Share a group"

    A group is a frozen value. Create one, such as `SLOW_API = Stale(if_error=600)`, and give it
    to every function that calls that API.

## Recap

- Options come in five groups, in the order of the decorator.
- Next: [Stale](stale.md).
