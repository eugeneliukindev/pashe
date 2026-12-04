# Stale results

A result is fresh for its `ttl`. Then it's gone, and the next call waits for the source.
[`Stale`][pashe.options.Stale] lets calls get a result past its TTL for a while longer. Every stale window is off until
you set it.

Give it to `Cache(...)` for every function of the cache, or to `@cache(...)` for one: see
[where each option goes](index.md#where-each-option-goes).

## Basic usage

Often a price a few seconds old is better than a wait. Give the function a stale window, and the old result answers in
it:

=== "Sync"

    ```python
    from pashe.options import Stale

    @cache(ttl=60, key="price:{product}", stale=Stale(while_revalidate=30))
    def get_price(product: str) -> int:
        row = fetch_one("SELECT price FROM products WHERE name = ?", product)
        return row["price"]
    ```

=== "Async"

    ```python
    from pashe.options import Stale

    @cache(ttl=60, key="price:{product}", stale=Stale(while_revalidate=30))
    async def get_price(product: str) -> int:
        row = await fetch_one("SELECT price FROM products WHERE name = ?", product)
        return row["price"]
    ```

??? example "The whole example"

    === "Sync"

        ```python hl_lines="4-6 32 35"
        --8<-- "staleness/while_revalidate_sync.py"

        --8<-- "staleness/while_revalidate_sync.use"
        ```

    === "Async"

        ```python hl_lines="6-8 35 38"
        --8<-- "staleness/while_revalidate_async.py"

        --8<-- "staleness/while_revalidate_async.use"
        ```

## How it works

A call 70 seconds later gets the old price at once, and one caller asks the database behind it. The next call has the
new price:

=== "with while_revalidate=30"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        code->>cache: 0 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 40
        cache-->>code: 40
        code->>db: set_price("Kettle", 45)
        rect rgba(128, 128, 128, 0.1)
            Note over code,db: 60 s, ttl=60 ends: the stale window of while_revalidate=30
            code->>cache: 70 s, get_price("Kettle")
            cache-->>code: 40
            cache-)db: SELECT, in the background
            db--)cache: 75 s, 45
        end
        code->>cache: 80 s, get_price("Kettle")
        cache-->>code: 45
    ```

=== "without"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        code->>cache: 0 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 40
        cache-->>code: 40
        code->>db: set_price("Kettle", 45)
        Note over code,db: 60 s, ttl=60 ends
        code->>cache: 70 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 75 s, 45
        cache-->>code: 45
        code->>cache: 80 s, get_price("Kettle")
        cache-->>code: 45
    ```

There's a stale window for each reason to take an old result, and you may set several. Each starts at the end of the
TTL.

## Answer at once while it refreshes

Within [`while_revalidate`][pashe.options.Stale(while_revalidate)], as in [How it works](#how-it-works), no caller waits
for the source. After the stale window, the next call waits for a load, as with no stale window at all.

!!! tip "Nobody should get an old result?"

    [`refresh_early`](stampede.md#refresh-before-the-ttl-ends) refreshes before the result goes stale.

## Answer while the source is down

[`if_error`][pashe.options.Stale(if_error)] is for a source that goes down. Without a stale result, the call raises.
With `IfError`, a call that hits one of the errors `on` names gets the old result instead, and the error goes to
`on_error`. A number or a `timedelta` in place of `IfError`, such as `if_error=600`, is `IfError` of every `Exception`
for that long, as `stale-if-error=600` of HTTP.

=== "Sync"

    ```python hl_lines="3-5 20 23"
    --8<-- "staleness/if_error_sync.py"

    --8<-- "staleness/if_error_sync.use"
    ```

=== "Async"

    ```python hl_lines="3-5 20 23"
    --8<-- "staleness/if_error_async.py"

    --8<-- "staleness/if_error_async.use"
    ```

The partner goes down after the first call:

=== "with IfError(600)"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant api as partner
        code->>cache: 0 s, get_rate("EUR")
        cache->>api: GET
        api-->>cache: 0.92
        cache-->>code: 0.92
        rect rgba(128, 128, 128, 0.1)
            Note over code,api: 60 s, ttl=60 ends: the stale window of IfError(600)
            code->>cache: 120 s, get_rate("EUR")
            cache->>api: GET
            api-->>cache: ConnectionError
            cache-->>code: 0.92
        end
        Note over code,api: 660 s, stale_for=600 ends
        rect rgba(128, 128, 128, 0.1)
            Note over code,api: the partner is down, and no stale result is left
            code->>cache: 720 s, get_rate("EUR")
            cache->>api: GET
            api-->>cache: ConnectionError
            cache-->>code: ConnectionError
        end
    ```

=== "without"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant api as partner
        code->>cache: 0 s, get_rate("EUR")
        cache->>api: GET
        api-->>cache: 0.92
        cache-->>code: 0.92
        Note over code,api: 60 s, ttl=60 ends
        rect rgba(128, 128, 128, 0.1)
            Note over code,api: the partner is down
            code->>cache: 120 s, get_rate("EUR")
            cache->>api: GET
            api-->>cache: ConnectionError
            cache-->>code: ConnectionError
            code->>cache: 720 s, get_rate("EUR")
            cache->>api: GET
            api-->>cache: ConnectionError
            cache-->>code: ConnectionError
        end
    ```

Any other error reaches the caller.

!!! warning "Name the errors of your source"

    By default `on` covers every `Exception`, so a stale result would hide your own bugs
    too. Name your source's errors, like `ConnectionError` above.

[`IfError`][pashe.options.IfError] takes [`stale_for`][pashe.options.IfError(stale_for)], how long past its TTL a result
answers, and [`on`][pashe.options.IfError(on)], the error it answers, or a tuple of them.

## Answer while the source is slow

[`if_slow`][pashe.options.Stale(if_slow)] is for a slow source, which holds up every call that waits for it. With
`IfSlow`, a call that has waited `after` gets the old result. The load goes on in the background for the calls after it.

=== "Sync"

    ```python hl_lines="5-7 29 32"
    --8<-- "staleness/if_slow_sync.py"

    --8<-- "staleness/if_slow_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 32 35"
    --8<-- "staleness/if_slow_async.py"

    --8<-- "staleness/if_slow_async.use"
    ```

The database turns slow after the first call:

=== "with IfSlow(300, after=1)"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        code->>cache: 0 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 40
        cache-->>code: 40
        rect rgba(128, 128, 128, 0.1)
            Note over code,db: 60 s, ttl=60 ends: the stale window of IfSlow(300, after=1)
            code->>cache: 70 s, get_price("Kettle")
            cache->>db: SELECT
            cache-->>code: 71 s, 40
            Note over db: the load goes on
            db--)cache: 75 s, 40, in the background
        end
        code->>cache: 80 s, get_price("Kettle")
        cache-->>code: 40
    ```

=== "without"

    ```mermaid
    ---
    config:
      sequence:
        mirrorActors: false
    ---
    sequenceDiagram
        participant code as your code
        participant cache@{ "type": "collections" }
        participant db@{ "type": "database", "alias": "database" }
        code->>cache: 0 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 40
        cache-->>code: 40
        Note over code,db: 60 s, ttl=60 ends
        code->>cache: 70 s, get_price("Kettle")
        cache->>db: SELECT
        db-->>cache: 75 s, 40
        cache-->>code: 40
        code->>cache: 80 s, get_price("Kettle")
        cache-->>code: 40
    ```

[`IfSlow`][pashe.options.IfSlow] takes [`stale_for`][pashe.options.IfSlow(stale_for)], how long past its TTL a result
answers, and [`after`][pashe.options.IfSlow(after)], how long a call waits before it gets the old result.

## Give a slow refresh more time

A refresh in the background may run for [`refresh_timeout`][pashe.options.Stale(refresh_timeout)], 60 seconds by
default. Past it:

1. On the async side the refresh is cancelled and goes to `on_error`, and the result stays stale.
2. Another process may refresh the key, should the one that did have died.

!!! note

    A thread can't be interrupted, so on the sync side a refresh past its time runs out.

Give a slow function a longer one.

=== "Sync"

    ```python hl_lines="4-6 28 31"
    --8<-- "options/refresh_for_sync.py"

    --8<-- "options/refresh_for_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 31 34"
    --8<-- "options/refresh_for_async.py"

    --8<-- "options/refresh_for_async.use"
    ```

## Several stale windows

Windows compose. With `Stale(while_revalidate=30, if_error=IfError(600, on=ConnectionError))`, the old
result answers at once for 30 seconds, and only instead of an error for 10 minutes:

| After the TTL | The source answers | The source fails |
| --- | --- | --- |
| up to 30 s | the old result, refreshed behind | the old result |
| up to 600 s | the call waits for the new one | the old result |
| later | the call waits for the new one | the error |

The backend keeps a result for its TTL and the longest stale window: here for 11 minutes, at a `ttl` of 60.

## Batches

A [batch](../batch.md) takes every window, per item.

### Answer a batch while the source is down

When a batch function raises, the items are one call:

1. If every item the function loads has a stale result within `if_error`, the call gets them.
2. If even one item has none, the call raises.

=== "Sync"

    ```python hl_lines="3-5 20 23"
    --8<-- "caching_functions/batches_if_error_sync.py"

    --8<-- "caching_functions/batches_if_error_sync.use"
    ```

=== "Async"

    ```python hl_lines="3-5 20 23"
    --8<-- "caching_functions/batches_if_error_async.py"

    --8<-- "caching_functions/batches_if_error_async.use"
    ```

### Answer a batch at once while it refreshes

The call answers at once with the stale items, and they refresh in the background together, in one load:

=== "Sync"

    ```python hl_lines="3-5 20 23"
    --8<-- "caching_functions/batches_while_revalidate_sync.py"

    --8<-- "caching_functions/batches_while_revalidate_sync.use"
    ```

=== "Async"

    ```python hl_lines="3-5 20 23"
    --8<-- "caching_functions/batches_while_revalidate_async.py"

    --8<-- "caching_functions/batches_while_revalidate_async.use"
    ```

An item that another call refreshes already isn't loaded twice: each item takes the lock of its refresh, as a function
does.

### Answer a batch while the source is slow

The batch waits `after` for its load only when every missing item has a stale result in the window: an item with none
has nothing to answer with, so then the call waits for the load. An item the function leaves out has no answer, not a
stale one.

## With a circuit breaker

Decorate the function with a breaker from another library, under the cache. While the breaker
is open, the call gets the stale result for its error, without waiting for the source.

!!! note

    This breaker guards the source. A [`CircuitBreaker`](../../breakers/circuit-breaker.md) of pashe guards the
    backend.
