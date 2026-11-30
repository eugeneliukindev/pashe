# Breakers

A breaker decides whether a call may reach a server, from how the server answered the calls before it.

!!! abstract "API Reference"

    [`Breaker`][pashe.breakers.Breaker] -
    [`CircuitBreaker`][pashe.breakers.CircuitBreaker] -
    [`NoOpBreaker`][pashe.breakers.NoOpBreaker]

## Which breaker to take

| Breaker | Take it when |
| --- | --- |
| [`CircuitBreaker`](circuit-breaker.md) | a server that's down makes every call wait for its timeout |
| `NoOpBreaker`, the default | that wait is fine: it skips nothing |
| [your own](custom.md) | calls should stop on another sign than failures in a row |

## Who takes one

[`RedisBackend`](../backends/redis/index.md#breaker), [`MemcachedBackend`](../backends/memcached.md) and
[`RedisPubSubBus`](../backends/near-cache/buses/redis.md#breaker) take it as `breaker`. Give one breaker to everything
over the same server, so all skip it together.
