# tags

[`invalidate_tags`][pashe.Cache.invalidate_tags] drops every result a tag names.

## Basic usage

When a user changes their profile, you want to drop every cached result about that user, not
hunt down each key. A tag names a group of results, so one call drops them all: everything about
one user, one team, or every user.

!!! info "Where it works"

    A tag is a key in the backend, with a version: a random value that an invalidation
    changes. Over Redis it covers every process on every machine. Over SQLite it covers every process
    on one machine, and over memory one process. See
    [Where each feature works](../../operations/choosing.md#where-each-feature-works).

Give the decorator [`tags`][pashe.Cache.__call__(tags)]: templates over the arguments, the same
way `key=` works. Then call [`cache.invalidate_tags`][pashe.Cache.invalidate_tags] with the tags
filled in.

=== "Sync"

    ```python hl_lines="32 38 45"
    --8<-- "invalidation/tags_sync.py"

    --8<-- "invalidation/tags_sync.use"
    ```

=== "Async"

    ```python hl_lines="36 42 49"
    --8<-- "invalidation/tags_async.py"

    --8<-- "invalidation/tags_async.use"
    ```

```text title="Timeline"
who        process 1    process 1    process 2    process 1    process 1
call       get_name(1)  get_name(2)  rename(1)    get_name(1)  get_name(2)
cache      empty        empty        drops 1      empty        Bob
SQL        SELECT       SELECT       UPDATE       SELECT
result     MISS Ada     MISS Bob                  MISS Grace   HIT Bob
-----------+------------+------------+------------+------------+------------> time
```

Want to drop a single result? `get_user.delete(1)` deletes it by its arguments: see
[get, set, refresh, delete](../methods.md).

## Parameters

- [`tags`][pashe.Cache.__call__(tags)]: of a decorator: templates over the arguments, as `key` is.
- [`tags`][pashe.Cache.invalidate_tags]: of `invalidate_tags`: the tags filled in, such as `"user:1"`.

## Batches

A batch takes [`tags`][pashe.Cache.batch(tags)] too: templates over its item, such as
`["user:{}"]`. One tag then drops both the result of `get_user(3)` and item 3 of
`get_users([...])`.

=== "Sync"

    ```python hl_lines="32 38"
    --8<-- "invalidation/batch_tags_sync.py"

    --8<-- "invalidation/batch_tags_sync.use"
    ```

=== "Async"

    ```python hl_lines="36 42"
    --8<-- "invalidation/batch_tags_async.py"

    --8<-- "invalidation/batch_tags_async.use"
    ```

See [batch](../batch.md).

## Digests

A tag with a digest, such as `user:{email:hmac}`, is stored filled in and hashed. To invalidate
it, build the same tag with
[`cache.fill`][pashe.Cache.fill]`("user:{email:hmac}", email=...)`. The `hmac` digest needs
the cache's `key_secret`.

=== "Sync"

    ```python hl_lines="33 40"
    --8<-- "invalidation/digest_tags_sync.py"

    --8<-- "invalidation/digest_tags_sync.use"
    ```

=== "Async"

    ```python hl_lines="36 43"
    --8<-- "invalidation/digest_tags_async.py"

    --8<-- "invalidation/digest_tags_async.use"
    ```

See [`fill`](../key.md#digests).
