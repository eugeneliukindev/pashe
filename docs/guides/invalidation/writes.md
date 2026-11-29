# Writes that invalidate

A write changes the data, so the results about it must go. You can call
`cache.invalidate_tags(...)` after each write by hand, or let the write do it.

Put [`cache.invalidates(tags=...)`][pashe.Cache.invalidates] on a function that writes, and it
invalidates the tags after every call. The templates are filled from the call's arguments, the same
way as `tags=`. So writing user 1 drops only the results for user 1.

=== "Sync"

    ```python hl_lines="13"
    --8<-- "caching_functions/invalidates_sync.py:show"
    ```

=== "Async"

    ```python hl_lines="13"
    --8<-- "caching_functions/invalidates_async.py:show"
    ```

The tags are invalidated even when the call raised. Why? A write that raised may still have
changed the data, like a commit whose answer got lost. If the backend fails to invalidate, the
error goes to `on_error`, and the results stay until their TTL ends.

## Writes in a transaction

Invalidate after the commit, not before it. Otherwise a read between the invalidation and the
commit loads the old row, since the write isn't committed yet, and stores it again. Then callers
get the old data until its TTL ends.

=== "Sync"

    ```python hl_lines="9 11"
    --8<-- "shop/data_changes_sync.py:show"
    ```

=== "Async"

    ```python hl_lines="9 11"
    --8<-- "shop/data_changes_async.py:show"
    ```

`@cache.invalidates` invalidates when the function returns. That fits a function whose
transaction ends inside it: put it above Django's `@transaction.atomic`, or on a function that
calls SQLAlchemy's `session.commit()`. If a caller commits the transaction instead, invalidate
after that commit yourself:

- Django: `transaction.on_commit(functools.partial(cache.invalidate_tags, f"user:{user_id}"))`
  runs after the commit of the outermost `atomic`, and not at all after a rollback;
- SQLAlchemy: `cache.invalidate_tags(...)` after `session.commit()`, or after the
  `with session.begin():` block.
