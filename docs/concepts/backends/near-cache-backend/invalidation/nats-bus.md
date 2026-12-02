# AsyncNATSBus

[`AsyncNATSBus`][pashe.contrib.nats.AsyncNATSBus] works over core NATS, for async code: nats-py has no sync client.
The near cache that writes publishes the keys it changed, and every other one drops its copies of them.

| | |
| --- | --- |
| Needs | an [`Invalidation`](index.md) of an [`AsyncNearCacheBackend`](../index.md), in several processes, and the `nats` extra |

## Basic usage

Pass it to the near cache in its [`invalidation`][pashe.backends.AsyncNearCacheBackend(invalidation)]:

=== "Async"

    ```python hl_lines="16"
    --8<-- "backends/nats_bus_async.py"
    ```

The near cache may be in front of any backend, such as memcached, which has no pub/sub of its own.

## Parameters

### `client`

[`client`][pashe.contrib.nats.AsyncNATSBus(client)] is a connected client of nats-py. It's yours: the bus never
closes it. It reconnects on its own, and the near cache drops every copy then.

!!! warning "A user who may not subscribe hears nothing"

    NATS tells it to the `error_cb` of the client, and not to the bus. The near cache then takes itself for subscribed,
    and its copies live out `local_ttl`. Give the user of the client both permissions, to publish and to subscribe.

### `subject`

Give every process of one cache the same [`subject`][pashe.contrib.nats.AsyncNATSBus(subject)], `pashe.invalidation` by
default. It names one subject: a wildcard or a space is refused.

### `breaker`

[`breaker`][pashe.contrib.nats.AsyncNATSBus(breaker)] skips a server that's down: see
[CircuitBreaker](../../circuit-breaker/index.md). A client that isn't connected fails at once, with no breaker too.

## Methods

### `publish`

Writes that skip every near cache aren't published: [`publish`][pashe.contrib.nats.AsyncNATSBus.publish] them
yourself, as with [`RedisPubSubBus`](redis-pubsub-bus.md#publish).
