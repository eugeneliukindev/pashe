# Error handling

A cached function never fails because of the cache. It raises what your function raises, and a few errors that are
answers. Everything else is worked around, and told to the hooks.

## What to catch

=== "Sync"

    ```python hl_lines="4-8 31 45"
    --8<-- "errors/handling_sync.py"


    --8<-- "errors/handling_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-10 34 48"
    --8<-- "errors/handling_async.py"


    --8<-- "errors/handling_async.use"
    ```

### PasheError

[`PasheError`][pashe.errors.PasheError] is the base of every error pashe raises. An error of your function stays as it
is.

## A cached function

| What happens | What the call does | What the hooks hear |
| --- | --- | --- |
| your function raises | raises it | nothing |
| it raises, within `Stale(if_error=...)` | returns the old result | `on_error`, `LOAD` |
| it raises an error of `NotFound(on=...)` | raises [`NotFoundError`](calls.md#notfounderror) | nothing |
| it runs past `Load(timeout=...)` | raises [`LoadTimeoutError`](calls.md#loadtimeouterror) | nothing |
| the backend is down | runs your function, or answers from the fallback | `on_error`, `GET` or `SET` |
| a stored result can't be read | runs your function | `on_error`, `DECODE`: [`CodecError`](backends.md#codecerror), [`CompressorError`](backends.md#compressorerror), [`CipherError`](backends.md#ciphererror) or [`EntryError`](backends.md#entryerror) |
| the result can't be stored | returns it | `on_error`, `ENCODE` or `SET` |
| the bus of a near cache is lost | reads the shared backend | `on_error`, `SUBSCRIBE` or `PUBLISH` |
| the version of a tag is broken | raises [`EntryError`](backends.md#entryerror) | nothing |
| Redis refuses the login or a command | raises the error of redis-py | nothing |

!!! warning "Give every cache a hook"

    Without one, nobody sees an error that was worked around. [Logging](../concepts/hooks/logging.md) is the least,
    and [Hooks](../concepts/hooks/index.md#hear-of-errors) tells what an error names.

## What you do by hand

You have to know whether it was done, so these raise [`BackendError`](backends.md#backenderror) while the backend fails.
With a [fallback](../concepts/cache/fallback.md):

- `get_user.get`, `values.get` and `values.get_many` get the fallback's answer, and `on_error` hears it.
- `get_user.set`, `values.set` and `values.set_many` store in the fallback, and `on_error` hears it. If the fallback
  stores nothing, they raise all the same.
- `delete`, `invalidate_tags`, `invalidate_all` and `values.add` raise all the same.
- `locks.lock` and `try_lock` raise: no fallback can promise a lock.
- `limiter.count` lets the call through, unless `fail_open=False`.

`get_user.refresh` is a call of your function, so it answers as one does.

## At import

A mistake in a decorator or an option raises [`InvalidOptionsError`](usage.md) or `TypeError` when the module is
imported, so it fails in your tests and not at the first call.
