# Performance

What makes a cache slow is round trips, bytes and loads, in this order. The numbers are from
[Benchmarks](../deep-dive/benchmarks.md), and [What a call costs](../deep-dive/cost.md) counts the round trips.

## Ask once for many items

A loop over a cached function makes a round trip for each item. A [batch](cache/batch.md) makes one for all of them, and one
query for what's missing.

=== "A loop"

    === "Sync"

        ```python hl_lines="38"
        --8<-- "performance/loop_sync.py"


        --8<-- "performance/loop_sync.use"
        ```

    === "Async"

        ```python hl_lines="42"
        --8<-- "performance/loop_async.py"


        --8<-- "performance/loop_async.use"
        ```

=== "A batch"

    === "Sync"

        ```python hl_lines="25"
        --8<-- "performance/batch_sync.py"


        --8<-- "performance/batch_sync.use"
        ```

    === "Async"

        ```python hl_lines="28"
        --8<-- "performance/batch_async.py"


        --8<-- "performance/batch_async.use"
        ```

## Read a key once in a request

The view, a permission check and a template ask for the same user: three round trips. Inside [`memo`](memo.md) it's one.

=== "Sync"

    ```python hl_lines="33 43"
    --8<-- "caching_functions/memo_sync.py"

    --8<-- "caching_functions/memo_sync.use"
    ```

=== "Async"

    ```python hl_lines="37 47"
    --8<-- "caching_functions/memo_async.py"

    --8<-- "caching_functions/memo_async.use"
    ```

## Take a fast codec

The default codec needs nothing installed, and it's not the fastest. 100 products:

| Codec | Bytes | Encode | Decode |
| --- | ---: | ---: | ---: |
| `JsonCodec`, the default | 11 715 | 67 us | 86 us |
| `MsgspecMsgpackCodec` | 8 693 | 18 us | 41 us |
| `OrjsonCodec` | 11 715 | 11 us | 38 us |

msgspec gives you your types back too: see [msgspec](../integrations/msgspec.md).

## Compress what is large

A value of kilobytes takes memory in Redis and time on the network. 100 products as MessagePack are 8 693 bytes, and 631
with zstd, for 16 us to compress and 6.5 us to restore. Small values stay as they are: see
[Compressors](cache/compressors.md#min_bytes).

## Keep hot keys near

A hit takes 93 us over Redis, nearly all of it the round trip, and 10 us in memory. A few hot keys get most of the
reads, so keep copies of them in the process: see [NearCacheBackend](backends/near-cache-backend/index.md).

## Don't keep what is cheap

A result the source returns in a millisecond costs a write and takes room. Keep only the slow ones, with
`Store(slower_than=0.1)`: see [`slower_than`](cache/options/store.md#slower_than).

## Don't let everybody load

When a hot key ends, every process loads it. `Stampede(lock_for=5)` makes it one load, and `refresh_early` makes it none
that anybody waits for: see [Stampede](cache/options/stampede.md).

## Invalidate by tag

Finding the keys to delete means scanning the database. A tag is one key, however many entries it drops, and its version
is read together with the entry, in the same round trip: see [tags](cache/tags.md#basic-usage).

## Don't wait for what is down

redis-py tries a failed command again for seconds, and each call waits. Turn its retries off, shorten `socket_timeout`,
and give the backend a breaker: see [RedisBackend](backends/redis-backend.md#retries) and [CircuitBreaker](backends/circuit-breaker.md).
