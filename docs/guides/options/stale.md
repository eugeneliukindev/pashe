# Stale

[`Stale`][pashe.options.Stale], from `pashe.options`, lets calls get a result past its TTL for a
while longer. Every window is off until you set it.

## Which window to take

| A call gets the stale result | Window | Who loads |
| --- | --- | --- |
| at once, while the result is refreshed | [`while_revalidate`](#while_revalidate) | one caller, in the background |
| when the source fails | [`if_error`](#if_error) | the call, which then gets the stale result |
| when the source is slow | [`if_slow`](#if_slow) | the call, which stops waiting `after` a while |

Windows compose: set any of them on one function. Each starts at the end of the TTL.

## How it works

### Storage time

A result is fresh for `ttl`. The backend keeps it longer, by the longest window of `Stale`, so
the stale result is still there when a call needs it. With `@cache(ttl=60,
stale=Stale(while_revalidate=30, if_error=IfError(stale_for=600)))`, the backend keeps it for
11 minutes: 60 seconds of the TTL, and 600 of the longest window.

### Batches

When a [batch](../cache/batch.md) function raises, the items are one call:

1. If every item the function loads has a stale result within `if_error`, the call gets them.
2. If even one item has none, the call raises.

=== "Sync"

    ```python hl_lines="23"
    --8<-- "caching_functions/batches_if_error_sync.py"

    --8<-- "caching_functions/batches_if_error_sync.use"
    ```

=== "Async"

    ```python hl_lines="23"
    --8<-- "caching_functions/batches_if_error_async.py"

    --8<-- "caching_functions/batches_if_error_async.use"
    ```

A batch waits for its load and never loads in the background. So it refuses `while_revalidate` and
`if_slow`.

### Circuit breaker

Decorate the function with a breaker from another library, under the cache. While the breaker
is open, the call gets the stale result for its error, without waiting for the source.

## Parameters

### `while_revalidate`

Right after the TTL, a call would have to wait for the refresh. Within
[`while_revalidate`][pashe.options.Stale(while_revalidate)], the call gets the stale result right
away, and one caller refreshes it in the background.

While the window lasts, no caller waits for the source. Want to refresh before the result goes
stale? See [`refresh_early`](stampede.md#refresh_early).

=== "Sync"

    ```python hl_lines="35"
    --8<-- "staleness/while_revalidate_sync.py"

    --8<-- "staleness/while_revalidate_sync.use"
    ```

=== "Async"

    ```python hl_lines="38"
    --8<-- "staleness/while_revalidate_async.py"

    --8<-- "staleness/while_revalidate_async.use"
    ```

```text title="Who is asked"
 0 s   MISS    you ---> cache ---> database    40
70 s   STALE   you ---> cache                  40, the old one, at once
                        cache ...> database    45, behind your back
71 s   HIT     you ---> cache                  45
```

### `if_error`

Your source goes down. Without a stale result, the call raises. Within
[`IfError`][pashe.options.IfError], given as [`if_error`][pashe.options.Stale(if_error)], a call that hits one of the
errors [`on`][pashe.options.IfError(on)] names gets the stale result instead, and the
error goes to `on_error`.

=== "Sync"

    ```python hl_lines="23"
    --8<-- "staleness/if_error_sync.py"

    --8<-- "staleness/if_error_sync.use"
    ```

=== "Async"

    ```python hl_lines="23"
    --8<-- "staleness/if_error_async.py"

    --8<-- "staleness/if_error_async.use"
    ```

```text title="Who is asked"
  0 s   MISS    you ---> cache ---> partner    0.92
120 s   STALE   you ---> cache --x  partner    0.92, the old one, no error
720 s   error   you ---> cache --x  partner    ConnectionError
```

#### `on`

[`on`][pashe.options.IfError(on)] names the error a stale result stands for, or a tuple of them. Any other error
reaches the caller.

!!! warning "Name the errors of your source"

    By default `on` covers every `Exception`, so a stale result would hide your own bugs
    too. Name your source's errors, like `ConnectionError` above.

### `if_slow`

A slow source holds up every call that waits for it. Within
[`IfSlow`][pashe.options.IfSlow], given as [`if_slow`][pashe.options.Stale(if_slow)], once a call has waited
[`after`][pashe.options.IfSlow(after)], it gets the stale result. The load goes on in the
background for the calls after it.

=== "Sync"

    ```python hl_lines="32"
    --8<-- "staleness/if_slow_sync.py"

    --8<-- "staleness/if_slow_sync.use"
    ```

=== "Async"

    ```python hl_lines="35"
    --8<-- "staleness/if_slow_async.py"

    --8<-- "staleness/if_slow_async.use"
    ```

```text title="Who is asked"
 0 s   MISS    you ---> cache ---> database    40
70 s   STALE   you ---> cache ---> database    40, the old one, after 0.1 s
                        cache ...> database    40, the same query goes on
71 s   HIT     you ---> cache                  40, the new one
```

#### `after`

[`after`][pashe.options.IfSlow(after)] is how long a call waits before it gets the stale result.

### `refresh_for`

[`refresh_for`][pashe.options.Stale(refresh_for)] is how long a refresh in the background may take,
60 seconds by default.

Past it:

1. On the async side the refresh is cancelled and goes to `on_error`, and the result stays stale.
   A thread can't be interrupted, so the sync side lets it run out.
2. Another process may refresh the key, should the one that did have died.

Give a slow function a longer `refresh_for`.

=== "Sync"

    ```python hl_lines="31"
    --8<-- "options/refresh_for_sync.py"

    --8<-- "options/refresh_for_sync.use"
    ```

=== "Async"

    ```python hl_lines="34"
    --8<-- "options/refresh_for_async.py"

    --8<-- "options/refresh_for_async.use"
    ```
