# Near cache

A few hot keys can send most of your reads to one Redis node. A near cache,
[`NearCacheBackend`][pashe.backends.NearCacheBackend], keeps copies of hot keys in each process's
memory, in front of a shared backend such as Redis. Reading a copy never leaves the process. Hot
keys stop loading one Redis node, and reads keep working for a while when Redis is slow.

Each process has its own copies. The bus tells every process that uses the shared backend when to
drop them: see [Where each feature works](../choosing.md#where-each-feature-works).

## A near cache in front of Redis

Without a near cache, every read of a hot key goes to the same Redis node. With one, a copy in
the process's memory answers the read right there. `local` is a `MemoryBackend`, and
`AsyncNearCacheBackend` is the async side.

=== "Sync"

    ```python hl_lines="8-12"
    --8<-- "backends/near_cache_sync.py"
    ```

=== "Async"

    ```python hl_lines="8-12"
    --8<-- "backends/near_cache_async.py"
    ```

```mermaid
flowchart LR
    subgraph p1["Process 1"]
        request(["a call"]) --> local1["local copy, 5 s"]
    end
    subgraph p2["Process 2"]
        local2["local copy"]
    end
    subgraph shared["Redis: every process"]
        redis[("entries")]
    end
    source["the function"]
    local1 -- "miss" --> redis
    redis -- "miss" --> source
    redis -. "the bus drops it" .-> local2
    classDef fromCache fill:#f7b500,color:#000000,stroke:#c98f00
    classDef fromSource fill:#2b5b84,color:#ffffff,stroke:#1f4466
    class local1,local2,redis fromCache
    class source fromSource
    style p1 fill:#2b5b8424,stroke:#2b5b84
    style p2 fill:#00968824,stroke:#009688
    style shared fill:#f7b5002e,stroke:#c98f00
```

How it reads and writes:

1. A read looks in local memory first. If there's a copy, you get it right away.
2. If there's no copy, the read goes to the shared backend, and the value is copied to local memory
   for `local_ttl` seconds. The limits of `local` cap the number of copies:
   `MemoryBackend(max_entries=...)`, `1000` by default.
3. A write goes to the shared backend and drops this process's copy of the key, so the next read
   here gets the new value.
4. Other processes still have their copies. Without a bus, each keeps returning its copy for up to
   `local_ttl`: that's how stale a near cache can get. With a bus, they hear about the write right
   away.

## Whether to take one, and which bus

| You have | Take | See |
| --- | --- | --- |
| a key read by most requests, such as settings or a catalog | `NearCacheBackend` in front of Redis | Near cache |
| keys written as often as read, or no tolerance for a copy up to `local_ttl` old | no near cache | |
| a near cache, writes only through pashe | `RedisPubSubBus` | [Telling the other processes](#telling-the-other-processes) |
| a near cache over a Redis Cluster | `RedisPubSubBus`, with `delivery=PubSubDelivery.SHARDED` on Redis 7 or later | [Writes through pashe](#writes-through-pashe) |
| a near cache, and other services or people write the same keys | `RedisPubSubBus`, and they publish what they wrote | [Writes past the near cache](#writes-past-the-near-cache) |
| one process, or copies that may live out `local_ttl` | `NoOpBus`, the default | [How long a copy lives](#how-long-a-copy-lives) |
| sync code over one Redis node, no near cache of pashe | the client-side cache of redis-py | [Redis and Valkey](backends/redis.md) |

## How long a copy lives

When another process writes a key and no bus tells you, your copy can still be returned for
[`local_ttl`][pashe.backends.NearCacheBackend(local_ttl)], 5 seconds by default. A shorter
`local_ttl` keeps copies fresher, but you read the shared backend more often.

=== "Sync"

    ```python hl_lines="10"
    --8<-- "backends/near_cache_local_ttl_sync.py"
    ```

=== "Async"

    ```python hl_lines="10"
    --8<-- "backends/near_cache_local_ttl_async.py"
    ```

## Telling the other processes

A [`bus`][pashe.backends.NearCacheBackend(bus)] carries "these keys changed" between the near
caches in every process. Only key names travel, never values. A near cache starts listening to its
bus on its first read. When a process hears about a key, it drops its copy, so its next read goes
to the shared backend.

```mermaid
sequenceDiagram
    box rgba(43,91,132,0.14) Process 1
        participant A as pashe
    end
    box rgba(247,181,0,0.18) Redis: every process
        participant R as Redis
    end
    box rgba(0,150,136,0.14) Process 2
        participant B as Near cache
    end
    A->>R: SET user:1
    A->>R: PUBLISH user:1
    R-->>B: RedisPubSubBus: drop user:1
```

[`RedisPubSubBus`][pashe.contrib.redis.RedisPubSubBus] works over any Redis or Valkey, on one node
or on a Redis Cluster. The near cache that writes publishes the keys it changed, and every other
one drops its copies of them.

### Writes through pashe

If every write goes through pashe, the near cache that writes publishes the changed keys on a
[`channel`][pashe.contrib.redis.RedisPubSubBus(channel)]. `AsyncRedisPubSubBus` is the async
side.

=== "Sync"

    ```python hl_lines="10"
    --8<-- "backends/pubsub_bus_sync.py"
    ```

=== "Async"

    ```python hl_lines="10"
    --8<-- "backends/pubsub_bus_async.py"
    ```

Give every process of one cache the same channel. Two caches that shouldn't hear each other get
different channels. Writes that skip pashe, from another service or by hand, aren't published, so
those copies live out their `local_ttl`.

Near caches can share a bus and its client. The async Redis Cluster client has pub/sub from
redis-py 8 on. With an older redis-py, `AsyncRedisPubSubBus` refuses it with
`InvalidOptionsError`.

On a Redis Cluster, a plain `PUBLISH` reaches every node, so each write costs every node of the
cluster a message. Pass
[`delivery=PubSubDelivery.SHARDED`][pashe.contrib.redis.RedisPubSubBus(delivery)] to send with
`SPUBLISH` instead: only the nodes that serve the slot of the channel get it. It works on one
node too, and needs Redis or Valkey 7 or later: an older server refuses `SPUBLISH`, and a write
raises the `ResponseError` of redis-py. When the cluster moves the slot of the channel, the near
caches subscribe again and drop every copy, as after a lost connection. Give every process of one
cache the same `delivery`, as the same channel.

### Writes past the near cache

A write that skips every near cache isn't published: a worker that caches without one, a script,
a `DEL` or `FLUSHDB` by hand. The copies of those keys live out their `local_ttl`. To drop them at
once, publish on the bus yourself, from any process: name the keys as Redis keeps them, with the
prefix of the cache, or publish `None` to drop every copy. `AsyncRedisPubSubBus` is the async side.

=== "Sync"

    ```python
    --8<-- "backends/publish_by_hand_sync.py"
    ```

=== "Async"

    ```python
    --8<-- "backends/publish_by_hand_async.py"
    ```

Give that bus the channel and the `delivery` of the near caches.

### When messages are lost

A message sent while a process is disconnected never reaches it. So whenever a bus can't be sure
it heard everything, say after a connection error, the near cache drops all its copies and starts
listening again on its own.

How long it waits before it listens again is
[`reconnect`][pashe.contrib.redis.RedisPubSubBus(reconnect)], a
[`Backoff`][pashe.buses.Backoff] from `pashe.buses`: 1 second at first, twice as long
after each failure in a row, up to 30 seconds. While it waits, the near cache hears nothing, so it
reads Redis past its copies. A shorter wait gets it back sooner; a longer one spares a Redis that is
down from every process at once.

```python
from redis import Redis

from pashe.buses import Backoff
from pashe.contrib.redis import RedisPubSubBus

client = Redis.from_url("redis://localhost:6379/0")
bus = RedisPubSubBus(client, reconnect=Backoff(first=0.5, longest=10))
```

A publish that fails because Redis is down isn't raised, because the write itself succeeded. The other processes then drop
their copies within `local_ttl` at the latest.

## Writing your own bus

Using another transport, such as NATS or Kafka? Subclass
[`InvalidationBus`][pashe.buses.InvalidationBus], or `AsyncInvalidationBus`, from
`pashe.buses`, and pass it as `bus=`. It reaches wherever your transport does.

You write two methods. [`publish`][pashe.buses.InvalidationBus.publish] sends the keys that
changed. [`subscribe`][pashe.buses.InvalidationBus.subscribe] is a generator of the keys
others changed: yield `None` whenever messages may have been lost, such as after a reconnect, and
reconnect on your own. The near cache reads it in a task or a thread of its own, so an error of
your bus, or of its hooks, never mixes with the other's. On the sync side, yield an empty list at
least once a second while nothing changes, so the near cache can stop reading when it closes.
A generator that keeps failing is opened again ever less often, up to 30 seconds apart.

## Recap

- `NearCacheBackend` keeps copies of hot keys in each process, for `local_ttl` at most.
- A bus drops them at once when a write goes through pashe, or when you publish the key.
- Next: [Fallback and breaker](fallback.md).
