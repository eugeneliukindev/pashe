# Load

[`Stampede`](../stampede/index.md) makes the callers of one key share a load. But a source can still drown
in loads of different keys, or hang on one of them. Let's say how much a load may cost.
[`Load`][pashe.options.Load] takes two options: how many loads run at once, and how long a call
waits for one.

!!! abstract "API Reference"

    [`Load`][pashe.options.Load]

## Which option to take

- [`max_at_once`](max-at-once.md): how many loads run at once.
- [`timeout`](timeout.md): how long a call waits for its load.
