# Buses

A bus tells the [near cache](../bus.md) of every process which keys changed.

!!! abstract "API Reference"

    [`InvalidationBus`][pashe.buses.InvalidationBus] -
    [`NoOpBus`][pashe.buses.NoOpBus]

## Which bus to take

| Bus | Take it when |
| --- | --- |
| [`RedisPubSubBus`](redis.md) | several processes keep copies of what Redis has |
| [`NoOpBus`](#noopbus), the default | there's one process, or copies may live out their `local_ttl` |
| [your own](custom.md) | your messages go over another transport, such as NATS |

## `NoOpBus`

[`NoOpBus`][pashe.buses.NoOpBus] tells nobody, and it's the default. Copies of other processes live out their
`local_ttl`. Take it for one process, or when an answer a few seconds old is fine.
