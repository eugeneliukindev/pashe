# SQLAlchemy

```python
from pashe.contrib.sqlalchemy import after_commit
```

[`after_commit`][pashe.contrib.sqlalchemy.after_commit] invalidates once a session of SQLAlchemy commits.
Your cached functions read rows through SQLAlchemy, and you want their results invalidated when a row
changes, right after the commit.

When the function that writes commits too, you need nothing from this page: put
[`@cache.invalidates`](../../concepts/cache/tags.md#invalidates) on it, and the tags go once it returns, after
its commit. This page is for the other case: one place writes, and another one commits. Such as a
FastAPI dependency that opens the session for every route, and commits after the route returns.

Here's a whole app of that kind: its model, its engine and sessions, a cache, one cached function,
a write, and two routes.

=== "Sync"

    ```python hl_lines="29 44"
    --8<-- "integrations/sqlalchemy_sync.py"
    ```

=== "Async"

    ```python hl_lines="30 45"
    --8<-- "integrations/sqlalchemy_async.py"
    ```

`get_session` commits after the route, so `rename` can't invalidate when it returns: the change
isn't committed yet. A read between the invalidation and the commit would load the old name and
store it again, for its whole TTL. And `get_session` serves every route, so it doesn't know which
tags to invalidate. [Transactions](../../concepts/cache/tags.md#transactions) shows both moments side by side.

## `after_commit`

`after_commit(session, callback, *args)` keeps the tags where the write is, and runs
`callback(*args)` once the transaction of the session commits. After `PUT /users/1?name=Grace`,
`GET /users/1` refreshes and returns `"Grace"`.

The same goes wherever the caller commits: a repository or a service that writes in the
transaction of its caller, several writes in one unit of work, a write inside `begin_nested()`.

### Parameters

#### `session`

[`session`][pashe.contrib.sqlalchemy.after_commit(session)] is the one whose commit it waits for.

#### `callback`

[`callback`][pashe.contrib.sqlalchemy.after_commit(callback)] runs then.

#### `*args`

What the callback is called with.

## When the callback runs

| What happens | What `after_commit` does |
| --- | --- |
| the outermost transaction commits | runs it |
| a savepoint of `begin_nested()` is released | nothing yet: it waits for the outermost commit |
| a rollback, of the transaction or of a savepoint | discards it |

SQLAlchemy fires its `after_commit` event for a savepoint too, so pashe follows each transaction
itself.

### Errors

A `BackendError` of the callback goes to the logger `pashe`: the commit is done, and the
results stay until their TTL ends.

Call it after a write of the session. Before the first one, the session runs in no transaction
yet, and `after_commit` raises `RuntimeError`: there is no commit to wait for.

## `AsyncSession`

The Async tab gives it an `AsyncSession` and an `AsyncCache`. `cache.invalidate_tags(...)`
returns a coroutine there, and pashe awaits it within the commit, so once `get_session` has
committed, the tags are already invalidated.
