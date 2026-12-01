# invalidate_all

[`invalidate_all`][pashe.Cache.invalidate_all] makes every result of a function, or of a cache, a miss.

## Basic usage

Sometimes a tag is too narrow. You fixed a bug in how reports are built, and every stored report
is wrong, whatever its day. Drop them all.
Need the space back? See [`delete_all`](delete-all.md).

=== "Sync"

    ```python hl_lines="29 32"
    --8<-- "invalidation/all_sync.py"

    --8<-- "invalidation/all_sync.use"
    ```

=== "Async"

    ```python hl_lines="36"
    --8<-- "invalidation/all_async.py"

    --8<-- "invalidation/all_async.use"
    ```

```text title="Timeline"
call       get_report       invalidate_all   get_report
cache      empty            drops them all   empty
SQL        SELECT                            SELECT
result     MISS 40                           MISS 40
-----------+----------------+----------------+----------------> time
```

## What it drops

Each entry carries two tags of pashe's own, besides yours: one of its function and one of the
whole cache. So dropping everything costs what one tag costs, with no scan:

| Call | Makes a miss of |
| --- | --- |
| [`get_report.invalidate_all()`][pashe.CachedFunction.invalidate_all] | every result of `get_report`, whatever its arguments |
| [`get_users.invalidate_all()`][pashe.CachedBatchFunction.invalidate_all] | every item of a batch function |
| [`cache.invalidate_all()`][pashe.Cache.invalidate_all] | every result and value of the cache; locks and rate limits stay |

As with tags, the entries stay in the backend until their TTL ends. pashe's own tags start with
`__`, so `tags=` refuses a tag of yours that starts with it.

### Type changes

Did the type of a result change? Then there's nothing to drop. An entry stored for another return
type is a miss already.
