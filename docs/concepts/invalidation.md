# Invalidation

The data changed, and results about it are wrong. There are four ways to drop them:

- [Tags](#tags): everything about one user or one team. Take it first.
- [After a write](#after-a-write): the same, done by the function that writes.
- [Everything](#everything): every result of a function, or of a cache.
- [Removing entries](#removing-entries): when you need the space back.

To drop one result you can name, see [Reading and writing](reading-and-writing.md#dropping).

## Tags

[`invalidate_tags`][pashe.Cache.invalidate_tags] drops every result a tag names.

When a user changes their profile, you want to drop every cached result about that user, not
hunt down each key. A tag names a group of results, so one call drops them all: everything about
one user, one team, or every user.

!!! info "Where it works"

    A tag is a key in the backend, with a version: a random value that an invalidation
    changes. Over Redis it covers every process on every machine. Over SQLite it covers every process
    on one machine, and over memory one process. See
    [Where each feature works](../choosing.md#where-each-feature-works).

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
[get, set, refresh, delete](reading-and-writing.md).

### Parameters

- [`tags`][pashe.Cache.__call__(tags)]: of a decorator: templates over the arguments, as `key` is.
- [`tags`][pashe.Cache.invalidate_tags]: of `invalidate_tags`: the tags filled in, such as `"user:1"`.

### Batches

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

See [batch](batches.md).

### Digests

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

See [`fill`](keys.md#digests).

## After a write

[`@cache.invalidates(...)`][pashe.Cache.invalidates] drops results after a write.

A write changes the data, so the results about it must go. You can call
`cache.invalidate_tags(...)` after each write by hand, or let the write do it.

Put `cache.invalidates(tags=...)` on a function that writes, and it
invalidates the tags after every call. The templates are filled from the call's arguments, the same
way as [`tags=`][pashe.Cache.invalidates(tags)]. So writing user 1 drops only the results for user 1.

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

```text title="Timeline"
who        process 1     process 2     process 1
call       get_user      rename        get_user
cache      empty         drops Ada     empty
SQL        SELECT        UPDATE        SELECT
result     MISS Ada                    MISS Grace
-----------+-------------+-------------+-------------> time
```

!!! warning "`invalidates` alone invalidates nothing"

    `cache.invalidates(tags=["user:1"])` with no function under it only makes a decorator. To
    invalidate right now, call `cache.invalidate_tags("user:1")`.

### Parameters

- [`tags`][pashe.Cache.invalidates(tags)]: templates over the arguments of the function that writes.

### Errors

The tags are invalidated even when the call raised. Why? A write that raised may still have
changed the data, like a commit whose answer got lost. If the backend fails to invalidate, the
error goes to `on_error`, and the results stay until their TTL ends.

### Transactions

Invalidate after the commit, not before it. Otherwise a read between the invalidation and the
commit loads the old row, since the write isn't committed yet, and stores it again. Then callers
get the old data until its TTL ends.

=== "Sync"

    ```python hl_lines="32 38 46 47"
    --8<-- "shop/data_changes_sync.py"

    --8<-- "shop/data_changes_sync.use"
    ```

=== "Async"

    ```python hl_lines="36 42 50 51"
    --8<-- "shop/data_changes_async.py"

    --8<-- "shop/data_changes_async.use"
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
| in a caller, with Django | `transaction.on_commit(functools.partial(cache.invalidate_tags, ...), robust=True)` in the function that writes, see [Django](../integrations/django.md#invalidation) |
| in a caller, with SQLAlchemy | `after_commit(session, cache.invalidate_tags, ...)` in the function that writes, see [SQLAlchemy](../integrations/sqlalchemy.md) |

Both run the invalidation after the commit of the outermost transaction, and not at all after a
rollback.

## Everything

[`invalidate_all`][pashe.Cache.invalidate_all] makes every result of a function, or of a cache, a miss.

Sometimes a tag is too narrow. You fixed a bug in how reports are built, and every stored report
is wrong, whatever its day. Drop them all.
Need the space back? See [`delete_all`](#removing-entries).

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

### What it drops

Each entry carries two tags of pashe's own, besides yours: one of its function and one of the
whole cache. So dropping everything costs what one tag costs, with no scan:

| Call | Makes a miss of |
| --- | --- |
| [`get_report.invalidate_all()`][pashe.CachedFunction.invalidate_all] | every result of `get_report`, whatever its arguments |
| [`get_users.invalidate_all()`][pashe.CachedBatchFunction.invalidate_all] | every item of a batch function |
| [`cache.invalidate_all()`][pashe.Cache.invalidate_all] | every result and value of the cache; locks and rate limits stay |

As with tags, the entries stay in the backend until their TTL ends. pashe's own tags start with
`__`, so `tags=` refuses a tag of yours that starts with it.

#### Type changes

Did the type of a result change? Then there's nothing to drop. An entry stored for another return
type is a miss already.

## Removing entries

[`cache.delete_all()`][pashe.Cache.delete_all] removes the entries from the backend: every one
under the cache's `prefix`, or with `starting_with="report:"`, those whose key starts with
`report:`. The cache's own keys, such as its locks and rate limits, stay. It returns how many
keys it removed.

=== "Sync"

    ```python
    --8<-- "methods/delete_all_sync.py"

    --8<-- "methods/delete_all_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "methods/delete_all_async.py"

    --8<-- "methods/delete_all_async.use"
    ```

### Parameters

- [`starting_with`][pashe.Cache.delete_all(starting_with)]: only the keys that start so, after the prefix.

### Cost

It's a scan of every key of the backend, a page at a time: on Redis, `SCAN` and `UNLINK`. A big
database takes a while, though no call blocks Redis for long. Only a backend that can find its
keys does it: memory, SQLite and Redis. Memcached can't, and neither can a near cache.
