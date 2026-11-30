# Stale

[`Stale`][pashe.options.Stale], from `pashe.options`, lets calls get a result past its TTL for a
while longer. Every window is off until you set it.

## Windows

| A call gets the stale result | Window | Who loads |
| --- | --- | --- |
| at once, while the result is refreshed | [`while_revalidate`](#stale-while-revalidate) | one caller, in the background |
| when the source fails | [`if_error`](#stale-if-error) | the call, which then gets the stale result |
| when the source is slow | [`if_slow`](#stale-if-slow) | the call, which stops waiting after `slow_after` |

Windows compose: set any of them on one function. Each starts at the end of the TTL.

## Stale while revalidate

Right after the TTL, a call would have to wait for the refresh. Within
[`while_revalidate`][pashe.options.Stale(while_revalidate)], the call gets the stale result right
away, and one caller refreshes it in the background.

=== "Sync"

    ```python hl_lines="16"
    --8<-- "staleness/while_revalidate_sync.py"
    ```

=== "Async"

    ```python hl_lines="16"
    --8<-- "staleness/while_revalidate_async.py"
    ```

<div class="pashe-timeline">
<div class="pashe-timeline__fresh" style="flex: 60" data-start="0"><b>HIT</b><br>fresh</div>
<div class="pashe-timeline__stale" style="flex: 30" data-start="60 s"><b>STALE_WHILE_REVALIDATE</b><br>at once, a refresh in the background</div>
<div class="pashe-timeline__source" data-start="90 s"><b>MISS</b><br>the call waits for the load</div>
</div>

While the window lasts, no caller waits for the source. Want to refresh before the result goes
stale? See [Refresh early](stampede.md#refresh-early).

### Refresh time

[`refresh_for`][pashe.options.Stale(refresh_for)] is how long a refresh in the background may take,
60 seconds by default. Past it:

1. On the async side the refresh is cancelled and goes to `on_error`, and the result stays stale.
   A thread can't be interrupted, so the sync side lets it run out.
2. Another process may refresh the key, should the one that did have died.

Give a slow function a longer `refresh_for`.

## Stale if error

Your source goes down. Without a stale result, the call raises. Within
[`if_error`][pashe.options.Stale(if_error)], a call that hits one of the
[`if_error_on`][pashe.options.Stale(if_error_on)] errors gets the stale result instead, and the
error goes to `on_error`.

=== "Sync"

    ```python hl_lines="17"
    --8<-- "staleness/if_error_sync.py"
    ```

=== "Async"

    ```python hl_lines="17"
    --8<-- "staleness/if_error_async.py"
    ```

<div class="pashe-timeline">
<div class="pashe-timeline__fresh" style="flex: 60" data-start="0"><b>HIT</b><br>fresh</div>
<div class="pashe-timeline__stale" style="flex: 600" data-start="60 s"><b>MISS</b> if the load succeeds, <b>STALE_IF_ERROR</b> if it raises one of if_error_on</div>
<div class="pashe-timeline__source" data-start="11 min"><b>the error</b><br>reaches the caller</div>
</div>

### Errors

[`if_error_on`][pashe.options.Stale(if_error_on)] names the errors a stale result stands for. Any
other error reaches the caller.

!!! warning "Name the errors of your source"

    By default `if_error_on` covers every `Exception`, so a stale result would hide your own bugs
    too. Name your source's errors, like `ConnectionError` and `TimeoutError` above.

### Batches

When a [batch](../caching/batches.md) function raises, the items are one call:

1. If every item the function loads has a stale result within `if_error`, the call gets them.
2. If even one item has none, the call raises.

=== "Sync"

    ```python hl_lines="14"
    --8<-- "caching_functions/batches_if_error_sync.py"
    ```

=== "Async"

    ```python hl_lines="14"
    --8<-- "caching_functions/batches_if_error_async.py"
    ```

A batch waits for its load and never loads in the background. So it refuses `while_revalidate` and
`if_slow`.

### Circuit breaker

Decorate the function with a breaker from another library, under the cache. While the breaker
is open, the call gets the stale result for its error, without waiting for the source.

## Stale if slow

A slow source holds up every call that waits for it. Within
[`if_slow`][pashe.options.Stale(if_slow)], once a call has waited
[`slow_after`][pashe.options.Stale(slow_after)], it gets the stale result. The load goes on in the
background for the calls after it. You need to set both: pashe refuses one without the other.

=== "Sync"

    ```python hl_lines="14"
    --8<-- "staleness/if_slow_sync.py"
    ```

=== "Async"

    ```python hl_lines="14"
    --8<-- "staleness/if_slow_async.py"
    ```

<div class="pashe-timeline">
<div class="pashe-timeline__source" style="flex: 20" data-start="0"><b>the call waits</b><br>for the load</div>
<div class="pashe-timeline__stale" style="flex: 80" data-start="0.2 s"><b>STALE_IF_SLOW</b><br>the stale result answers, the load goes on</div>
<div class="pashe-timeline__fresh" data-start="the load ends"><b>stored</b><br>for the next calls</div>
</div>

## Storage time

A result is fresh for `ttl`. The backend keeps it longer, by the longest window of `Stale`, so
the stale result is still there when a call needs it. With `@cache(ttl=60,
stale=Stale(while_revalidate=30, if_error=600))`, the backend keeps it for 11 minutes:

<div class="pashe-timeline">
<div class="pashe-timeline__fresh" style="flex: 60" data-start="0"><b>HIT</b><br>fresh</div>
<div class="pashe-timeline__stale" style="flex: 30" data-start="60 s"><b>STALE_WHILE_REVALIDATE</b><br>at once, a refresh in the background</div>
<div class="pashe-timeline__stale" style="flex: 570" data-start="90 s"><b>STALE_IF_ERROR</b><br>only if the load raises</div>
<div class="pashe-timeline__source" data-start="11 min"><b>gone</b><br>the backend drops it</div>
</div>

Next: [Stampede](stampede.md).
