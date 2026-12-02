# Stale

[`Stale`][pashe.options.Stale] lets calls get a result past its TTL for a while longer. Every window is off until you
set it.

| | |
| --- | --- |
| Import | `from pashe.options import IfError, IfSlow, Stale` |
| Needs | a function under [`@cache`](../cached.md), [`@cache.batch`](../batch.md) or [values](../values.md) |
| Extra | none |
| Sides | sync and async; `if_slow` waits on both, and cancels a slow refresh on the async side alone |

## Basic usage

A result is fresh for its `ttl`. Then it's gone, and the next call waits for the source:

=== "Sync"

    ```python
    @cache(ttl=60, key="price:{product}")
    def get_price(product: str) -> int:
        row = fetch_one("SELECT price FROM products WHERE name = ?", product)
        return row["price"]
    ```

=== "Async"

    ```python
    @cache(ttl=60, key="price:{product}")
    async def get_price(product: str) -> int:
        row = await fetch_one("SELECT price FROM products WHERE name = ?", product)
        return row["price"]
    ```

Often a price a few seconds old is better than a wait. Give the function a window, and the old result answers in it:

=== "Sync"

    ```python
    @cache(ttl=60, key="price:{product}", stale=Stale(while_revalidate=30))
    def get_price(product: str) -> int:
        row = fetch_one("SELECT price FROM products WHERE name = ?", product)
        return row["price"]
    ```

=== "Async"

    ```python
    @cache(ttl=60, key="price:{product}", stale=Stale(while_revalidate=30))
    async def get_price(product: str) -> int:
        row = await fetch_one("SELECT price FROM products WHERE name = ?", product)
        return row["price"]
    ```

A call 70 seconds later gets the old price at once, and one caller asks the database behind it. The next call has the
new price:

```text title="without"
time      your code                     @cache                 database
              |                           |                       |
0 s           |--- get_price("Kettle") -->|------- SELECT ------->|
              |<----------- 40 -----------|<--------- 40 ---------|
              |                           |                       |
              |------------- set_price("Kettle", 45) ------------>|
              |                           |                       |
60 s      ======================== ttl=60 ends ========================
              |                           |                       |
70 s          |--- get_price("Kettle") -->|------- SELECT ------->|
              |                           |                       |
75 s          |<----------- 45 -----------|<--------- 45 ---------|
              |                           |                       |
80 s          |--- get_price("Kettle") -->|                       |
              |<----------- 45 -----------|                       |
```

```text title="with while_revalidate=30"
time      your code                     @cache                 database
              |                           |                       |
0 s           |--- get_price("Kettle") -->|------- SELECT ------->|
              |<----------- 40 -----------|<--------- 40 ---------|
              |                           |                       |
              |------------- set_price("Kettle", 45) ------------>|
              |                           |                       |
60 s      ======================== ttl=60 ends ========================
              |                           |                       |
70 s          |--- get_price("Kettle") -->|                       |
              |<----------- 40 -----------|....... SELECT .......>|
75 s          |                           |<......... 45 .........|
              |                           |                       |
80 s          |--- get_price("Kettle") -->|                       |
              |<----------- 45 -----------|                       |
```

??? example "The whole example"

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

There's a window for each reason to take an old result, and you may set several. Each starts at the end of the TTL.

## Parameters

| Parameter | Default | Change it when |
| --- | --- | --- |
| [`while_revalidate`](#while_revalidate) | 0, off | a result a little old is better than a wait |
| [`if_error`](#if_error) | None, off | the source fails now and then |
| [`if_slow`](#if_slow) | None, off | the source hangs now and then |
| [`refresh_timeout`](#refresh_timeout) | 60 s | a refresh takes longer, or must give up sooner |

### `while_revalidate`

Within `while_revalidate`, as in [Basic usage](#basic-usage), no caller waits for the source. After the window, the
next call waits for a load, as with no window at all.

Want to refresh before the result goes stale, so nobody gets an old one? See
[`refresh_early`](stampede.md#refresh_early).

### `if_error`

Your source goes down. Without a stale result, the call raises. With `IfError`, a call that hits one of the errors `on`
names gets the old result instead, and the error goes to `on_error`.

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

```text title="without"
time      your code                     @cache                     partner
              |                           |                           |
0 s           |----- get_rate("EUR") ---->|----------- GET ---------->|
              |<---------- 0.92 ----------|<---------- 0.92 ----------|
              |                           |                           |
60 s      ========================== ttl=60 ends ==========================
              |                           |                           |
120 s         |----- get_rate("EUR") ---->|----------- GET ---------->|
              |<---- ConnectionError -----|<---- ConnectionError -----|
              |                           |                           |
660 s         |                           |                           |
              |                           |                           |
720 s         |----- get_rate("EUR") ---->|----------- GET ---------->|
              |<---- ConnectionError -----|<---- ConnectionError -----|
```

```text title="with IfError(stale_for=600)"
time      your code                     @cache                     partner
              |                           |                           |
0 s           |----- get_rate("EUR") ---->|----------- GET ---------->|
              |<---------- 0.92 ----------|<---------- 0.92 ----------|
              |                           |                           |
60 s      ========================== ttl=60 ends ==========================
              |                           |                           |
120 s         |----- get_rate("EUR") ---->|----------- GET ---------->|
              |<---------- 0.92 ----------|<---- ConnectionError -----|
              |                           |                           |
660 s     ====================== stale_for=600 ends =======================
              |                           |                           |
720 s         |----- get_rate("EUR") ---->|----------- GET ---------->|
              |<---- ConnectionError -----|<---- ConnectionError -----|
```

Any other error reaches the caller.

!!! warning "Name the errors of your source"

    By default `on` covers every `Exception`, so a stale result would hide your own bugs
    too. Name your source's errors, like `ConnectionError` above.

#### `IfError`

[`IfError`][pashe.options.IfError] takes [`stale_for`][pashe.options.IfError(stale_for)], how long past its TTL a result
answers, and [`on`][pashe.options.IfError(on)], the error it answers, or a tuple of them.

### `if_slow`

A slow source holds up every call that waits for it. With `IfSlow`, a call that has waited `after` gets the old result.
The load goes on in the background for the calls after it.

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

```text title="without"
time      your code                     @cache                 database
              |                           |                       |
0 s           |--- get_price("Kettle") -->|------- SELECT ------->|
              |<----------- 40 -----------|<--------- 40 ---------|
              |                           |                       |
60 s      ======================== ttl=60 ends ========================
              |                           |                       |
70 s          |--- get_price("Kettle") -->|------- SELECT ------->|
71 s          |                           |                       |
75 s          |<----------- 40 -----------|<--------- 40 ---------|
              |                           |                       |
80 s          |--- get_price("Kettle") -->|                       |
              |<----------- 40 -----------|                       |
```

```text title="with IfSlow(stale_for=300, after=1)"
time      your code                     @cache                 database
              |                           |                       |
0 s           |--- get_price("Kettle") -->|------- SELECT ------->|
              |<----------- 40 -----------|<--------- 40 ---------|
              |                           |                       |
60 s      ======================== ttl=60 ends ========================
              |                           |                       |
70 s          |--- get_price("Kettle") -->|------- SELECT ------->|
71 s          |<----------- 40 -----------|                       :
75 s          |                           |<......... 40 .........|
              |                           |                       |
80 s          |--- get_price("Kettle") -->|                       |
              |<----------- 40 -----------|                       |
```

#### `IfSlow`

[`IfSlow`][pashe.options.IfSlow] takes [`stale_for`][pashe.options.IfSlow(stale_for)], how long past its TTL a result
answers, and [`after`][pashe.options.IfSlow(after)], how long a call waits before it gets the old result.

### `refresh_timeout`

A refresh in the background may run for `refresh_timeout`, 60 seconds by default. Past it:

1. On the async side the refresh is cancelled and goes to `on_error`, and the result stays stale.
   A thread can't be interrupted, so the sync side lets it run out.
2. Another process may refresh the key, should the one that did have died.

Give a slow function a longer one.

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

## Several windows

Windows compose. With `Stale(while_revalidate=30, if_error=IfError(stale_for=600, on=ConnectionError))`, the old
result answers at once for 30 seconds, and only instead of an error for 10 minutes:

| After the TTL | The source answers | The source fails |
| --- | --- | --- |
| up to 30 s | the old result, refreshed behind | the old result |
| up to 600 s | the call waits for the new one | the old result |
| later | the call waits for the new one | the error |

The backend keeps a result for its TTL and the longest window: here for 11 minutes, at a `ttl` of 60.

## Batches

When a [batch](../batch.md) function raises, the items are one call:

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

## With a circuit breaker

Decorate the function with a breaker from another library, under the cache. While the breaker
is open, the call gets the stale result for its error, without waiting for the source.
