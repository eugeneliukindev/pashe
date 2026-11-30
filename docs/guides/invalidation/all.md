# Everything at once

Sometimes a tag is too narrow. You fixed a bug in how reports are built, and every stored report
is wrong, whatever its day. Or the cache takes space you need back now. Let's drop them all.

=== "Sync"

    ```python hl_lines="20 24"
    --8<-- "invalidation/all_sync.py"
    ```

=== "Async"

    ```python hl_lines="20 24"
    --8<-- "invalidation/all_async.py"
    ```

## Make them all misses

Each entry carries two tags of pashe's own, besides yours: one of its function and one of the
whole cache. So dropping everything costs what one tag costs, with no scan:

| Call | Makes a miss of |
| --- | --- |
| [`get_report.invalidate_all()`][pashe.CachedFunction.invalidate_all] | every result of `get_report`, whatever its arguments |
| [`get_users.invalidate_all()`][pashe.CachedBatchFunction.invalidate_all] | every item of a batch function |
| [`cache.invalidate_all()`][pashe.Cache.invalidate_all] | every result and value of the cache; locks and rate limits stay |

They all take [`invalidation=Invalidation.SOFT`](tags.md#a-soft-invalidation), to make the results
stale instead.

As with tags, the entries stay in the backend until their TTL ends. pashe's own tags start with
`__`, so `tags=` refuses a tag of yours that starts with it.

!!! tip "Did the type of a result change?"

    Then there's nothing to drop. An entry stored for another return type is a miss already.

## Free the space now

[`cache.delete_all()`][pashe.Cache.delete_all] removes the entries from the backend: every one
under the cache's `prefix`, or with `starting_with="report:"`, those whose key starts with
`report:`. The cache's own keys, such as its locks and rate limits, stay. It returns how many
keys it removed.

It's a scan of every key of the backend, a page at a time: on Redis, `SCAN` and `UNLINK`. A big
database takes a while, though no call blocks Redis for long. Only a backend that can find its
keys does it: memory, SQLite and Redis. Memcached can't, and neither can a near cache.

## Recap

- `invalidate_all()` of a function or of the cache: misses at once, for the cost of one tag.
- `delete_all()`: the keys go now, for the cost of a scan.
- Next: [Batches](../caching/batches.md).
