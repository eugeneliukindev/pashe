# Tags

When a user changes their profile, you want to drop every cached result about that user, not
hunt down each key. A tag names a group of results, so one call drops them all: everything about
one user, one team, or every user.

!!! info "Where it works"

    A tag is a key in the backend, with a version: a random value that an invalidation
    changes. Over Redis it covers every process on every machine. Over SQLite it covers every process
    on one machine, and over memory one process. See
    [Where each feature works](../choosing.md#where-each-feature-works).

## Usage

Give the decorator [`tags`][pashe.Cache.__call__(tags)]: templates over the arguments, the same
way `key=` works. Then call [`cache.invalidate_tags`][pashe.Cache.invalidate_tags] with the tags
filled in.

=== "Sync"

    ```python hl_lines="11 20-22"
    --8<-- "invalidation/tags_sync.py"
    ```

=== "Async"

    ```python hl_lines="11 20-22"
    --8<-- "invalidation/tags_async.py"
    ```

Want to drop a single result? `get_user.delete(1)` deletes it by its arguments: see
[Writing and dropping a result](../caching/writing.md).

## Batches

A batch takes [`tags`][pashe.Cache.batch(tags)] too: templates over its item, such as
`["user:{}"]`. One tag then drops both the result of `get_user(3)` and item 3 of
`get_users([...])`.

=== "Sync"

    ```python hl_lines="16"
    --8<-- "invalidation/batch_tags_sync.py"
    ```

=== "Async"

    ```python hl_lines="16"
    --8<-- "invalidation/batch_tags_async.py"
    ```

See [Batches](../caching/batches.md).

## Digests

A tag with a digest, such as `user:{email:hmac}`, is stored filled in and hashed. To invalidate
it, build the same tag with
[`cache.fill`][pashe.Cache.fill]`("user:{email:hmac}", email=...)`. The `hmac` digest needs
the cache's `key_secret`.

=== "Sync"

    ```python hl_lines="17"
    --8<-- "invalidation/digest_tags_sync.py"
    ```

=== "Async"

    ```python hl_lines="19"
    --8<-- "invalidation/digest_tags_async.py"
    ```

See [`fill`](../caching/keys.md#digests).

Next: [Writes that invalidate](writes.md).
