# Tutorial: a shop

This page builds an online shop, from its first cached query to a service of many processes.
Each example is a whole program: copy it and run it. A function marked
`your database` stands for yours. Pick **Sync** or **Async** once, and every example on every page
switches with it.

The diagram above each example shows what it does. Yellow means the answer comes from the
cache, blue means the call reaches the source, and a box is a process or Redis, as
[Core concepts](concepts.md#where-each-feature-works) explains.

## 1. A slow query

Your product page reads its product from the database on every request. Cache it for five
minutes:

=== "Sync"

    ```python hl_lines="24"
    --8<-- "shop/slow_query_sync.py"
    ```

=== "Async"

    ```python hl_lines="24"
    --8<-- "shop/slow_query_async.py"
    ```

```text title="Queries to the database"
get_product(1)  1 query
get_product(1)  0 queries
```

`MsgspecJsonCodec` rebuilds a `Product` from the cached function's return annotation. The
default `JsonCodec` refuses a dataclass when you decorate the function.

**The guide:** [Caching a function](guides/caching/decorator.md) and [Codecs](guides/setup/codecs.md).

## 2. Data that changes

A new price has to show up at once, on the product page and on every list of its category. Tag
what depends on what, and tell the cache when you write. `change_price` stores the new price with
`get_product.set` and drops every list tagged `category:coffee`. The next `list_category` call
refreshes it.

=== "Sync"

    ```python hl_lines="37"
    --8<-- "shop/data_changes_sync.py"
    ```

=== "Async"

    ```python hl_lines="37"
    --8<-- "shop/data_changes_async.py"
    ```

`set` stores the new product without a query. The tag drops every list of the category in one
write, no matter how many there are.

**The guide:** [Writing and dropping a result](guides/caching/writing.md) and [Tags](guides/invalidation/tags.md).

## 3. A partner that fails

Prices show in the customer's currency, and the rates come from a partner API that's down now
and then. A rate that's an hour old beats an error page. And when the partner doesn't know a
currency, you don't want to ask again on every request:

```mermaid
flowchart LR
    fresh["fresh: HIT"] -- "ttl is over" --> load{"ask the partner"}
    load -- "rate" --> stored["store it: MISS"]
    load -- "httpx.HTTPError" --> stale["the last rate, for up to an hour: STALE_IF_ERROR"]
    load -- "UnknownCurrencyError" --> missing["NotFoundError, remembered for 10 min: NOT_FOUND"]
    classDef fromCache fill:#f7b500,color:#000000,stroke:#c98f00
    classDef fromSource fill:#2b5b84,color:#ffffff,stroke:#1f4466
    class fresh,stale,missing fromCache
    class load,stored fromSource
```

=== "Sync"

    ```python hl_lines="30"
    --8<-- "shop/partner_sync.py"
    ```

=== "Async"

    ```python hl_lines="30"
    --8<-- "shop/partner_async.py"
    ```

A call for an unknown currency raises `NotFoundError`. For the next ten minutes, that answer
comes from the cache.

**The guide:** [Stale](guides/options/stale.md) and [Negative](guides/options/negative.md).

## 4. An expensive report under load

A day's sales report takes seconds to build. When it expires, every admin who opens the
dashboard at that moment would start building a new one:

```mermaid
sequenceDiagram
    box rgba(43,91,132,0.14) Process 1
        participant A as Admin 1
    end
    box rgba(0,150,136,0.14) Process 2
        participant B as Other admins
    end
    box rgba(247,181,0,0.18) SQLite: every process of the machine
        participant R as SQLite
    end
    participant DB as Database
    A->>R: miss, take the load lock
    B->>R: miss, the lock is taken: wait
    A->>DB: the only query
    A->>R: store the report, release the lock
    R-->>B: the same report
```

=== "Sync"

    ```python hl_lines="21"
    --8<-- "shop/report_sync.py"
    ```

=== "Async"

    ```python hl_lines="21"
    --8<-- "shop/report_async.py"
    ```

**The guide:** [Stampede](guides/options/stampede.md).

## 5. A feed of many products

The home page shows fifty prices. Fifty cached calls mean fifty round trips to the cache. A
batch function reads them all in one and queries only the missing ones:

=== "Sync"

    ```python hl_lines="13"
    --8<-- "shop/feed_sync.py"
    ```

=== "Async"

    ```python hl_lines="13"
    --8<-- "shop/feed_async.py"
    ```

```text title="Queries to the database"
get_prices([1, 2])     1 query
get_prices([1, 2, 3])  1 query
```

**The guide:** [Batches](guides/caching/batches.md).

## 6. A token that says how long it lives

The payment provider hands out access tokens and tells you how long each one is valid. Keep
each token that long, minus a minute of margin:

<div class="pashe-timeline">
<div class="pashe-timeline__fresh" style="flex: 3540" data-start="0"><b>HIT</b><br>the same token for every call</div>
<div class="pashe-timeline__source" style="flex: 60" data-start="59 min"><b>MISS</b><br>a new token, the old one still valid</div>
<div class="pashe-timeline__stale" data-start="60 min"><b>the old token</b><br>expires, used by no call</div>
</div>

=== "Sync"

    ```python hl_lines="20"
    --8<-- "shop/token_sync.py"
    ```

=== "Async"

    ```python hl_lines="20"
    --8<-- "shop/token_async.py"
    ```

**The guide:** [TTL](guides/caching/ttl.md).

## 7. Logins, quotas and a nightly job

The limits and locks live in the backend, so every process of the shop shares them. Five failed
logins for an email in 15 minutes ban it for an hour. A partner gets 100 searches a minute. The
nightly export runs in one process while the others skip it.

=== "Sync"

    ```python hl_lines="13"
    --8<-- "shop/limits_sync.py"
    ```

=== "Async"

    ```python hl_lines="13"
    --8<-- "shop/limits_async.py"
    ```

**The guide:** [Locks](guides/locks.md) and [Rate limits](guides/rate-limits.md).

## 8. A web service

Here's the product page over HTTP, with caching headers and a quota for each client:

```mermaid
sequenceDiagram
    participant Client
    participant MW as CacheHeadersMiddleware
    participant App as product_page
    Client->>MW: GET /products/1
    MW->>App: product_page(1)
    App-->>MW: body, from get_product, with its ttl=300 left
    MW-->>Client: 200, ETag, Cache-Control private max-age
    Client->>MW: GET /products/1, If-None-Match
    MW->>App: request
    App-->>MW: the same body
    MW-->>Client: 304, without the body
```

=== "Sync"

    ```python hl_lines="8 20 45"
    --8<-- "shop/web_sync.py"
    ```

=== "Async"

    ```python hl_lines="8 20 45"
    --8<-- "shop/web_async.py"
    ```

Send a second request with the first one's `ETag` in `If-None-Match`, and you get `304`, with no
body:

```console title="Two requests to the service" hl_lines="5 6 7 11"
$ curl -i http://localhost:8000/products/1
HTTP/1.1 200 OK
content-length: 68
content-type: application/json
etag: "558ab5fd04ed91e5448d53a2115d8dfb"
cache-control: private, max-age=299
cache-status: pashe; hit; ttl=299

{"id":1,"name":"Coffee beans","category":"coffee","price_cents":990}
$ curl -i http://localhost:8000/products/1 -H 'If-None-Match: "558ab5fd04ed91e5448d53a2115d8dfb"'
HTTP/1.1 304 Not Modified
etag: "558ab5fd04ed91e5448d53a2115d8dfb"
cache-control: private, max-age=299
cache-status: pashe; hit; ttl=299
```

**The guide:** [HTTP caching headers](guides/web/headers.md).

## 9. Many processes in production

Every worker on every server shares Redis. Each keeps hot entries in its own memory for five
seconds, and it answers from a fallback while Redis is down:

```mermaid
flowchart LR
    subgraph p1["Process 1, a worker"]
        request(["a call"]) --> local["its memory, 5 s"]
        fallback["the fallback in memory"]
    end
    subgraph shared["Redis: every process"]
        redis[("entries")]
    end
    source["the function"]
    local -- "miss" --> redis
    redis -- "miss" --> source
    redis -. "down" .-> fallback
    redis -. "a write elsewhere drops the copy" .-> local
    style p1 fill:#2b5b8424,stroke:#2b5b84
    style shared fill:#f7b5002e,stroke:#c98f00
    classDef fromCache fill:#f7b500,color:#000000,stroke:#c98f00
    classDef fromSource fill:#2b5b84,color:#ffffff,stroke:#1f4466
    class local,redis,fallback fromCache
    class source fromSource
```

=== "Sync"

    ```python
    --8<-- "shop/production_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "shop/production_async.py"
    ```

**The guide:** [Near cache](guides/setup/near-cache.md) and [Fallback and breaker](guides/setup/fallback.md).

Next: the guides, from [Caching a function](guides/caching/decorator.md) on.
