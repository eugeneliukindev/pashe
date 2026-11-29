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

!!! tip "Share a group"

    A group is a frozen value. Create one, such as `SLOW_API = Stale(if_error=600)`, and give it
    to every function that calls that API.

## Recap

- Options come in five groups, in the order of the decorator.
- Each has its page next: start with [Stale](stale.md).
