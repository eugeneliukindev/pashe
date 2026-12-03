# NATS bus

[`AsyncNATSBus`][pashe.contrib.nats.AsyncNATSBus] works over core NATS, for async code: nats-py has no sync client.
The near cache that writes publishes the keys it changed, and every other one drops its copies of them.

!!! note ""

    Needs an [`AsyncNearCacheBackend`](../index.md) that takes it as its `bus`, in several processes, and the [`nats`
    extra](../../../../installation.md#backends-and-buses).

## Basic usage

Pass it to the near cache as its [`bus`][pashe.backends.AsyncNearCacheBackend(bus)]:

=== "Async"

    ```python hl_lines="6 15"
    --8<-- "backends/nats_bus_async.py"
    ```

## How it works

The near cache may be in front of any backend, such as memcached, which has no pub/sub of its own.

## Give it a client

[`client`][pashe.contrib.nats.AsyncNATSBus(client)] is a connected client of nats-py. It's yours: the bus never
closes it. It reconnects on its own, and the near cache drops every copy then.

!!! warning "A user who may not subscribe hears nothing"

    NATS tells it to the `error_cb` of the client, and not to the bus. The near cache then takes itself for subscribed,
    and its copies live out `local_ttl`. Give the user of the client both permissions, to publish and to subscribe.

## Name the subject

Give every process of one cache the same [`subject`][pashe.contrib.nats.AsyncNATSBus(subject)], `pashe.invalidation` by
default. It names one subject: a wildcard or a space is refused.

## Skip a dead server

[`breaker`][pashe.contrib.nats.AsyncNATSBus(breaker)] skips a server that's down: see
[CircuitBreaker](../../../breakers/circuit-breaker.md). A client that isn't connected fails at once, with no breaker
too.

## Publish writes that skip pashe

Writes that skip every near cache aren't published: [`publish`][pashe.contrib.nats.AsyncNATSBus.publish] them
yourself, as with [`RedisPubSubBus`](redis-pubsub-bus.md#publish-writes-that-skip-pashe).
