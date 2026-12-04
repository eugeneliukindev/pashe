# Performance

What makes a cache slow is round trips, bytes and loads, in this order. The numbers are from
[Benchmarks](../deep-dive/benchmarks.md), and [What a call costs](../deep-dive/cost.md) counts the round trips.

## Ask once for many items

A loop over a cached function makes a round trip for each item. A [batch](cache/batch.md) makes one for all of them, and
one query for what's missing.

=== "A loop"

    === "Sync"

        ```python hl_lines="4-5 27 38"
        --8<-- "performance/loop_sync.py"

        --8<-- "performance/loop_sync.use"
        ```

    === "Async"

        ```python hl_lines="6-7 30 42"
        --8<-- "performance/loop_async.py"

        --8<-- "performance/loop_async.use"
        ```

=== "A batch"

    === "Sync"

        ```python hl_lines="4-5 22 25"
        --8<-- "performance/batch_sync.py"

        --8<-- "performance/batch_sync.use"
        ```

    === "Async"

        ```python hl_lines="6-7 25 28"
        --8<-- "performance/batch_async.py"

        --8<-- "performance/batch_async.use"
        ```

## Read a key once in a request

The view, a permission check and a template ask for the same user: three round trips. Inside [`memo`](memo.md) it's one.

## Use a fast codec

The default [`JSONCodec`][pashe.codecs.JSONCodec] needs nothing installed, and it's not the fastest. For 100
products, [`MsgspecMsgpackCodec`][pashe.contrib.msgspec.MsgspecMsgpackCodec] encodes almost four times faster,
decodes twice as fast, and gives you your types back: [Choosing a codec](cache/codecs/index.md#choosing-a-codec), and
the numbers in [Benchmarks](../deep-dive/benchmarks.md#codecs).

## Compress what is large

A value of kilobytes takes memory in Redis and time on the network. 100 products as MessagePack are 8 693 bytes, and 631
with zstd, for 16 us to compress and 6.5 us to restore. Small values stay as they are:
[Compressors](cache/compressors/index.md#small-values).

## Keep hot keys near

A hit takes 110 us over Redis, nearly all of it the round trip, and 16 us in memory. A few hot keys get most of the
reads, so store copies of them in the process with a [near cache](backends/near-cache-backend/index.md).

## Don't store what is cheap

A result the source returns in a millisecond costs a write and takes room. Keep only the slow ones, with
[`Store(slower_than=1)`](cache/options/store.md#store-only-slow-loads).

## Don't let everybody load

When a hot key ends, every process loads it. [`Stampede`](cache/options/stampede.md) makes it one load, or none that
anybody waits for.

## Invalidate by tag

Finding the keys to delete means scanning the database. A [tag](cache/tags.md#basic-usage) costs the same round trip
for one entry and for a million.

## Don't wait for what is down

!!! warning "redis-py retries a failed command for seconds, and each call waits"

    Turn its retries off, shorten `socket_timeout`, and give the backend a breaker:
    [Retries](backends/redis-backend.md#retries) and [Circuit breaker](breakers/circuit-breaker.md).
