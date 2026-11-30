# Stampede

When a popular key expires, every caller misses at the same moment, and they all ask the source.
That's a stampede. [`Stampede`][pashe.options.Stampede], from `pashe.options`, keeps your source
from getting all those calls at once. How many loads run at once, and for how long, is [Load](../load/index.md).

!!! abstract "API Reference"

    [`Stampede`][pashe.options.Stampede] -
    [`XFetch`][pashe.options.XFetch]

Some options work in the memory of one process. Others hold a lock in the backend, so they cover
every process that uses it: see [Where each feature works](../../operations/choosing.md#where-each-feature-works).

## Which option to take

- [`share_loads`](share-loads.md): the callers of one process share a load.
- [`lock_for`](lock-for.md): the processes share a load.
- [`refresh_early`](refresh-early.md): a hot key refreshes before its TTL ends.
- [`XFetch`](xfetch.md): the same, at a moment it picks itself.
- [`jitter`](jitter.md): entries stored together expire apart.

## Which refresh to take

| Option | When it acts | What a call gets |
| --- | --- | --- |
| `Stampede(refresh_early=10)` | in the last 10 seconds of the `ttl` | a fresh result, and a refresh runs |
| `Stampede(refresh_early=XFetch())` | before the end of the `ttl`, by chance | a fresh result, and one call refreshes |
| [`Stale(while_revalidate=30)`](../stale/while-revalidate.md) | in the 30 seconds after the `ttl` | a stale result, and a refresh runs |
| `Stampede(jitter=0.1)` | when the entry is stored | nothing different: its `ttl` is up to 10% shorter or longer |

## Batches

A [batch](../../cache/batch.md) takes `jitter`, but it refuses `lock_for` and
`refresh_early`. Why? A batch waits for its own load and never loads in the background.
