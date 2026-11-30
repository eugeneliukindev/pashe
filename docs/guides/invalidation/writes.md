# Writes that invalidate

A write changes the data, so the results about it must go. You can call
`cache.invalidate_tags(...)` after each write by hand, or let the write do it.

Put [`cache.invalidates(tags=...)`][pashe.Cache.invalidates] on a function that writes, and it
invalidates the tags after every call. The templates are filled from the call's arguments, the same
way as `tags=`. So writing user 1 drops only the results for user 1.

=== "Sync"

    ```python hl_lines="13"
    --8<-- "caching_functions/invalidates_sync.py"
    ```

=== "Async"

    ```python hl_lines="13"
    --8<-- "caching_functions/invalidates_async.py"
    ```

The tags are invalidated even when the call raised. Why? A write that raised may still have
changed the data, like a commit whose answer got lost. If the backend fails to invalidate, the
error goes to `on_error`, and the results stay until their TTL ends.

Is a slightly old result fine while it refreshes? Pass
[`invalidation=Invalidation.SOFT`](tags.md#a-soft-invalidation).

!!! warning "`invalidates` alone invalidates nothing"

    `cache.invalidates(tags=["user:1"])` with no function under it only makes a decorator. To
    invalidate right now, call `cache.invalidate_tags("user:1")`.

## Writes in a transaction

Invalidate after the commit, not before it. Otherwise a read between the invalidation and the
commit loads the old row, since the write isn't committed yet, and stores it again. Then callers
get the old data until its TTL ends.

=== "Sync"

    ```python hl_lines="36 38"
    --8<-- "shop/data_changes_sync.py"
    ```

=== "Async"

    ```python hl_lines="36 38"
    --8<-- "shop/data_changes_async.py"
    ```

`@cache.invalidates` invalidates when the function returns. That fits a function whose
transaction ends inside it: put it above Django's `@transaction.atomic`, or on a function that
calls SQLAlchemy's `session.commit()`. Often, though, a caller commits: a view with
`ATOMIC_REQUESTS`, a FastAPI dependency that opens the session for every route, a service that
calls several writes in one transaction. Then wait for that commit:

| Where the transaction commits | What to use |
| --- | --- |
| in the function that writes | `@cache.invalidates(tags=[...])` |
| in a caller, with Django | `transaction.on_commit(functools.partial(cache.invalidate_tags, ...), robust=True)` in the function that writes, see [Django](../integrations/django.md#dropping-results-when-a-row-changes) |
| in a caller, with SQLAlchemy | `after_commit(session, cache.invalidate_tags, ...)` in the function that writes, see [SQLAlchemy](../integrations/sqlalchemy.md) |

Both run the invalidation after the commit of the outermost transaction, and not at all after a
rollback.

## Recap

- `@cache.invalidates(tags=[...])` drops the tags after every call of a function that writes.
- In a transaction, invalidate after the commit.
- Next: [Everything at once](all.md).
