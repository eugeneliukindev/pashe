# Circuit breakers

```python
from pashe.breakers import CircuitBreaker, NoOpBreaker
```

A server that is down makes every call wait for its timeout before the fallback or the source answers. A breaker
skips the server for a while, so the calls stop waiting.

!!! note ""

    Needs a backend or a bus that takes a `breaker`: see [Who takes a breaker](#who-takes-a-breaker).

## Who takes a breaker

[`RedisBackend`](../backends/redis-backend.md#skip-a-dead-server),
[`PsycopgBackend`](../backends/postgres-backend.md#skip-a-dead-server),
[`MemcachedBackend`](../backends/memcached-backend.md#skip-a-dead-server) and the buses, such as
[`RedisPubSubBus`](../backends/near-cache-backend/invalidation/redis-pubsub-bus.md#skip-a-dead-server), take it as
`breaker`. Give one breaker to everything over the same server, so all skip it together, such as a backend and the bus
of its near cache. A hook hears through `on_circuit` when the breaker opens and closes, so you can alert when Redis is
down.

## Choosing a breaker

| Breaker | Take it when |
| --- | --- |
| [`CircuitBreaker`](circuit-breaker.md) | a server that's down makes every call wait for its timeout |
| `NoOpBreaker`, the default | that wait is fine: it skips nothing |
| [your own](breaker.md) | calls should stop on another sign than failures in a row |
