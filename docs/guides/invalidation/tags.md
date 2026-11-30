# Tags

When a user changes their profile, you want to drop every cached result about that user, not
hunt down each key. A tag names a group of results, so one call drops them all: everything about
one user, one team, or every user.

!!! info "Where it works"

    A tag is a counter in the backend. Over Redis it covers every process on every machine. Over
    SQLite it covers every process on one machine, and over memory one process. See
    [Where each feature works](../choosing.md#where-each-feature-works).

## Tagging a result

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
[`@cache`](../caching/decorator.md#reading-and-writing-a-result).

## Tags of a batch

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

## A tag with a digest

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

See [`fill`](../caching/keys.md#digests-and-cachefill).

## A soft invalidation

A tag that a thousand results carry, such as `catalog`, turns them all into misses at once, and
the next calls all load. Want them to keep answering while they reload? Invalidate it softly:

=== "Sync"

    ```python hl_lines="15 21"
    --8<-- "invalidation/soft_sync.py"
    ```

=== "Async"

    ```python hl_lines="15 21"
    --8<-- "invalidation/soft_async.py"
    ```

With [`Invalidation.SOFT`][pashe.options.Invalidation], the results turn stale instead.
[`Stale(while_revalidate=...)`](../options/stale.md#stale-while-revalidate) answers each at once
while one call reloads it in the background.

The calls get the old result a little longer: fine for a catalog, wrong for a permission. A
function with no `while_revalidate` takes a soft invalidation as a hard one, and a hard one after
a soft one wins.

[`@cache.invalidates`][pashe.Cache.invalidates(invalidation)] and `invalidate_all` of the cache, of
a function and of a batch take `invalidation=` too. A batch reloads nothing in the background, so
there the old results only answer for an error of the function, within
[`Stale.if_error`](../options/stale.md#stale-if-error).

## Recap

- `tags=` names groups of results; `cache.invalidate_tags(...)` makes a group misses, for two
  calls to the backend per tag.
- `Invalidation.SOFT` makes them stale instead, so they answer while they reload.
- Next: [Everything at once](all.md), when a tag is too narrow.
