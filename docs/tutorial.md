# Tutorial: a shop

We'll put a cache in front of a slow database, one problem at a time. After each step we ask the same
question: how many queries do the visitors cost?

Every step is a whole program. At its end stand calls: `assert` tells what each returns, and the comment what
happened.

## 1. No cache

A product page asks the database for a price, and a query takes a while:

=== "Sync"

    ```python
    --8<-- "tutorial/no_cache_sync.py"

    --8<-- "tutorial/no_cache_sync.use"
    ```

=== "Async"

    ```python
    --8<-- "tutorial/no_cache_async.py"

    --8<-- "tutorial/no_cache_async.use"
    ```

Five visitors cost five queries, one after another or all at once.

## 2. Cache the query

We add a cache, and keep each price for a minute:

=== "Sync"

    ```python hl_lines="5-6 28 31"
    --8<-- "tutorial/cached_sync.py"

    --8<-- "tutorial/cached_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-8 31 34"
    --8<-- "tutorial/cached_async.py"

    --8<-- "tutorial/cached_async.use"
    ```

The second visitor costs no query. And when the minute is over and three visitors come at the same moment, they
cost one: the first loads, and the others wait for its result.

## 3. Nobody waits

Once a minute, someone waits for the query. We let visitors see the old price while a new one is loaded:

=== "Sync"

    ```python hl_lines="4-6 28 31"
    --8<-- "tutorial/stale_sync.py"

    --8<-- "tutorial/stale_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 31 34"
    --8<-- "tutorial/stale_async.py"

    --8<-- "tutorial/stale_async.use"
    ```

After 61 seconds the visitor gets the old price at once, and the next one gets the new price. Nobody waited.

## 4. The database goes down

Now an error of the database is an error page. A price half an hour old is better:

=== "Sync"

    ```python hl_lines="4-6 32 35 38"
    --8<-- "tutorial/failing_sync.py"

    --8<-- "tutorial/failing_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 35 38 41"
    --8<-- "tutorial/failing_async.py"

    --8<-- "tutorial/failing_async.use"
    ```

The kettle was loaded before, so visitors still see its price. The lamp never was, so its error gets through.

## 5. A price changes

A minute is too long for a new price. We tag the result, and invalidate the tag after the write:

=== "Sync"

    ```python hl_lines="4-6 32 35 39 48"
    --8<-- "tutorial/changing_sync.py"

    --8<-- "tutorial/changing_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 35 38 42 51"
    --8<-- "tutorial/changing_async.py"

    --8<-- "tutorial/changing_async.use"
    ```

The next visitor gets the new price.

## 6. A page with many prices

The home page shows every product. A batch loads them in one query, and each is stored on its own:

=== "Sync"

    ```python hl_lines="4-6 32 35 39 48 51"
    --8<-- "tutorial/listing_sync.py"

    --8<-- "tutorial/listing_sync.use"
    ```

=== "Async"

    ```python hl_lines="6-8 35 38 42 51 54"
    --8<-- "tutorial/listing_async.py"

    --8<-- "tutorial/listing_async.use"
    ```

After the change, the second call queries the kettle alone. The tag `price:Kettle` invalidated its result in the list
and in `get_price`.

## 7. Many processes

So far each process has a cache of its own. We move it to Redis, so all of them share it, and ask two more
things of it: one
process loads while the others wait, and calls are answered while Redis is down.

```sh
docker run --rm -p 6379:6379 redis:8
```

=== "Sync"

    ```python hl_lines="7-11 37-42 45 49-50 60"
    --8<-- "tutorial/production_sync.py"

    --8<-- "tutorial/production_sync.use"
    ```

=== "Async"

    ```python hl_lines="8-12 39-44 47 51-52 62"
    --8<-- "tutorial/production_async.py"

    --8<-- "tutorial/production_async.use"
    ```

## Recap

Here's what each step bought, in one table:

| | Without a cache | With it | From |
| --- | --- | --- | --- |
| two visitors in a minute | two queries | one query | `@cache(ttl=60)` |
| three at once, nothing stored | three queries | one query | on by default |
| the minute is over | a visitor waits | nobody waits | `while_revalidate` |
| the database is down | an error page | the last price, for an hour | `if_error` |
| a price changes | | the next visitor sees it | `invalidate_tags` |
| a page of many prices | | one query for the missing ones | `@cache.batch` |
| two processes miss at once | a query each | one query | `lock_ttl` |
| Redis is down | | one load per price, process and 30 seconds | `Fallback` |
