# tags

```python
from pashe import AsyncCache, Cache
```

When a user changes their profile, you want to invalidate every cached result about that user, not hunt down each key.
[`tags`][pashe.Cache.__call__(tags)] name what a result is about, so one call invalidates them all: everything about one
user, one team, or every user.

!!! info "Where it works"

    A tag is a key in the backend, with a version: a random value that an invalidation
    changes. Over Redis or Postgres it covers every process on every machine. Over SQLite it covers every process
    on one machine, and over memory one process. See
    [Where each feature works](../../choosing.md#where-each-feature-works).

## Basic usage

Give the decorator `tags`, and call [`cache.invalidate_tags`][pashe.Cache.invalidate_tags] with them filled in:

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

## Parameters

### `tags`

[`tags`][pashe.Cache.__call__(tags)] of `@cache` are templates over the arguments, as `key` is.

## Methods

They belong to [`Cache`](index.md). A single result goes by its arguments instead: `get_user.delete(1)`, see
[`@cache`](cached.md#methods).

### `invalidate_tags`

[`cache.invalidate_tags("user:1")`][pashe.Cache.invalidate_tags] takes the tags filled in. It writes one key of the
backend for each, however many entries carry them, and reaches every process over it.

#### Parameters

##### `mode`

A miss after each write sends every caller of a popular tag to the database at once. With
[`mode=Invalidation.SOFT`][pashe.options.Invalidation.SOFT] the results of the tags are stale from now instead: a
function with [`Stale(while_revalidate=...)`](options/stale.md#while_revalidate) answers with the old result at once
and loads the new one in the background, as it does past its TTL. The window counts from the invalidation; past it,
or without the window, a result is a miss, as with the default `Invalidation.HARD`.

=== "Sync"

    ```python hl_lines="6 35 44"
    --8<-- "invalidation/soft_sync.py"

    --8<-- "invalidation/soft_sync.use"
    ```

=== "Async"

    ```python hl_lines="8 38 47"
    --8<-- "invalidation/soft_async.py"

    --8<-- "invalidation/soft_async.use"
    ```

A soft invalidation reads the version of each tag and replaces it only if no one changed it meanwhile, so it costs
two calls to the backend a tag. A hard invalidation of the same tag at the same moment wins: the soft one gives way to
it.

### `invalidates`

[`@cache.invalidates(...)`][pashe.Cache.invalidates] invalidates results after a write. It takes
[`mode`](#mode) as `invalidate_tags` does.

A write changes the data, so the results about it must go. You can call
`cache.invalidate_tags(...)` after each write by hand, or let the write do it.

Put `cache.invalidates(tags=...)` on a function that writes, and it
invalidates the tags after every call. The templates are filled from the call's arguments, the same
way as [`tags=`][pashe.Cache.invalidates(tags)]. So writing user 1 invalidates only the results for user 1.

=== "Sync"

    ```python hl_lines="36 41"
    --8<-- "caching_functions/invalidates_sync.py"

    --8<-- "caching_functions/invalidates_sync.use"
    ```

=== "Async"

    ```python hl_lines="40 45"
    --8<-- "caching_functions/invalidates_async.py"

    --8<-- "caching_functions/invalidates_async.use"
    ```

!!! warning "`invalidates` alone invalidates nothing"

    `cache.invalidates(tags=["user:1"])` with no function under it only makes a decorator. To
    invalidate right now, call `cache.invalidate_tags("user:1")`.

#### Errors

The tags are invalidated even when the call raised. Why? A write that raised may still have
changed the data, like a commit whose answer got lost. If the backend fails to invalidate, the
error goes to `on_error`, and the results stay until their TTL ends.

#### Transactions

Invalidate after the commit, not before it. Otherwise a read between the invalidation and the
commit loads the old row, since the write isn't committed yet, and stores it again. Then callers
get the old data until its TTL ends:

=== "before the commit"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant rename as rename()
        participant reader as reader
        participant cache@{ "type": "collections" }
        participant database@{ "type": "database" }
        rename->>database: 1 s, UPDATE, Grace, no commit
        rename->>cache: 2 s, invalidate_tags
        reader->>cache: 3 s, get_name(1)
        cache->>database: SELECT
        database-->>cache: Ada
        cache-->>reader: Ada
        rename->>database: 4 s, COMMIT
        rect rgba(128, 128, 128, 0.1)
            Note over rename,database: the old name stays for its whole TTL
            reader->>cache: 5 s, get_name(1)
            cache-->>reader: Ada
        end
    ```

=== "after the commit"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant rename as rename()
        participant reader as reader
        participant cache@{ "type": "collections" }
        participant database@{ "type": "database" }
        rename->>database: 1 s, UPDATE, Grace, no commit
        reader->>cache: 3 s, get_name(1)
        cache-->>reader: Ada
        rename->>database: 4 s, COMMIT
        rename->>cache: invalidate_tags
        reader->>cache: 5 s, get_name(1)
        cache->>database: SELECT
        database-->>cache: Grace
        cache-->>reader: Grace
    ```

[Show a change at once](../../recipes/show-changes.md) is a whole program.

!!! failure "Don't: invalidate before the commit"

    ```python hl_lines="24"
    --8<-- "mistakes/invalidate_before_commit_wrong.py"

    --8<-- "mistakes/invalidate_before_commit_wrong.use"
    ```

!!! success "Do: invalidate after the commit"

    ```python hl_lines="26"
    --8<-- "mistakes/invalidate_before_commit_right.py"

    --8<-- "mistakes/invalidate_before_commit_right.use"
    ```

#### Where it commits

`@cache.invalidates` invalidates when the function returns. That fits a function whose
transaction ends inside it: put it above Django's `@transaction.atomic`, or on a function that
calls SQLAlchemy's `session.commit()`. Often, though, a caller commits: a view with
`ATOMIC_REQUESTS`, a FastAPI dependency that opens the session for every route, a service that
calls several writes in one transaction. Then wait for that commit:

| Where the transaction commits | What to use |
| --- | --- |
| in the function that writes | `@cache.invalidates(tags=[...])` |
| in a caller, with Django | `transaction.on_commit(functools.partial(cache.invalidate_tags, ...), robust=True)` in the function that writes, see [Django](../../integrations/frameworks/django.md#invalidation) |
| in a caller, with SQLAlchemy | `after_commit(session, cache.invalidate_tags, ...)` in the function that writes, see [SQLAlchemy](../../integrations/frameworks/sqlalchemy.md) |

Both run the invalidation after the commit of the outermost transaction, and not at all after a
rollback.

### `invalidate_all`

[`invalidate_all`][pashe.Cache.invalidate_all] makes every result of a function, or of a cache, a miss. Each takes
[`mode`](#mode) as `invalidate_tags` does.

Sometimes a tag is too narrow. You fixed a bug in how reports are built, and every stored report
is wrong, whatever its day. Invalidate them all.
Need the space back? See [`delete_all`](#delete_all).

=== "Sync"

    ```python hl_lines="29 32 39 43"
    --8<-- "invalidation/all_sync.py"

    --8<-- "invalidation/all_sync.use"
    ```

=== "Async"

    ```python hl_lines="36"
    --8<-- "invalidation/all_async.py"

    --8<-- "invalidation/all_async.use"
    ```

#### What it invalidates

Each entry carries two tags of pashe's own, besides yours: one of its function and one of the
whole cache. So invalidating everything costs what one tag costs, with no scan:

| Call | Makes a miss of |
| --- | --- |
| [`get_report.invalidate_all()`][pashe.CachedFunction.invalidate_all] | every result of `get_report`, whatever its arguments |
| [`get_users.invalidate_all()`][pashe.CachedBatchFunction.invalidate_all] | every item of a batch function |
| [`cache.invalidate_all()`][pashe.Cache.invalidate_all] | every result and value of the cache; locks and rate limits stay |

As with tags, the entries stay in the backend until their TTL ends. pashe's own tags start with
`__`, so `tags=` refuses a tag of yours that starts with it.

##### Type changes

Did the type of a result change? Then there's nothing to invalidate. An entry stored for another return
type is a miss already.

### `delete_all`

[`cache.delete_all()`][pashe.Cache.delete_all] removes the entries from the backend: every one
under the cache's `prefix`, or with `starting_with="report:"`, those whose key starts with
`report:`. The cache's own keys, such as its locks and rate limits, stay. It returns how many
keys it removed.

=== "Sync"

    ```python hl_lines="36"
    --8<-- "methods/delete_all_sync.py"

    --8<-- "methods/delete_all_sync.use"
    ```

=== "Async"

    ```python hl_lines="39"
    --8<-- "methods/delete_all_async.py"

    --8<-- "methods/delete_all_async.use"
    ```

#### Cost

It's a scan of every key of the backend, a page at a time: on Redis, `SCAN` and `UNLINK`, on Postgres one `DELETE`. A
big database takes a while, though no call blocks Redis for long. memcached lists no keys by how they start, so it walks
every key of its server: see [MemcachedBackend](../backends/memcached-backend.md#delete_all). A near cache deletes in
its shared backend, and every near cache drops all its copies.

## Batches

A batch takes [`tags`][pashe.Cache.batch(tags)] too: templates over its item, such as
`["user:{}"]`. One tag then invalidates both the result of `get_user(3)` and item 3 of
`get_users([...])`.

=== "Sync"

    ```python hl_lines="32 38 46"
    --8<-- "invalidation/batch_tags_sync.py"

    --8<-- "invalidation/batch_tags_sync.use"
    ```

=== "Async"

    ```python hl_lines="36 42"
    --8<-- "invalidation/batch_tags_async.py"

    --8<-- "invalidation/batch_tags_async.use"
    ```

See [batch](batch.md).

## Digests

A tag with a digest, such as `user:{email:hmac}`, is stored filled in and hashed. To invalidate
it, build the same tag with
[`cache.format`][pashe.Cache.format]`("user:{email:hmac}", email=...)`. The `hmac` digest needs
the cache's `hmac_key`.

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

See [`format`](key.md#digests).
