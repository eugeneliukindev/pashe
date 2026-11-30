# Events

A cache calls [`on_call`][pashe.hooks.Hook.on_call] for every call and
[`on_error`][pashe.hooks.Hook.on_error] for every error it works around. A rate limit calls
[`on_rate_limit`][pashe.hooks.Hook.on_rate_limit]. A near cache calls
[`on_near_read`][pashe.hooks.Hook.on_near_read] and `on_near_flush`. A circuit breaker calls
[`on_circuit`][pashe.hooks.Hook.on_circuit].

!!! abstract "API Reference"

    [`Hook`][pashe.hooks.Hook] -
    [`Outcome`][pashe.hooks.Outcome] -
    [`CacheStatus`][pashe.hooks.CacheStatus] -
    [`Failure`][pashe.hooks.Failure] -
    [`Operation`][pashe.hooks.Operation] -
    [`RateLimitDecision`][pashe.hooks.RateLimitDecision] -
    [`NearRead`][pashe.hooks.NearRead] -
    [`Circuit`][pashe.hooks.Circuit]

## `Outcome`

`on_call` gets an [`Outcome`][pashe.hooks.Outcome], one per call, or per key of a batch. Its `status` is a
[`CacheStatus`][pashe.hooks.CacheStatus]: [every answer a call can get](../../concepts.md#every-answer-a-call-can-get).

## `Failure`

`on_error` gets a [`Failure`][pashe.hooks.Failure]. Its `operation` is an
[`Operation`][pashe.hooks.Operation], which tells what the cache was doing, and what it did instead.

## Other events

A rate limit tells its [`RateLimitDecision`][pashe.hooks.RateLimitDecision], a near cache each
[`NearRead`][pashe.hooks.NearRead], and a breaker each [`Circuit`][pashe.hooks.Circuit] that opens or closes.

## Labels

Which fields make good metric labels? The ones with only a few values: a
[`RateLimitDecision`][pashe.hooks.RateLimitDecision]'s `label`, a
[`NearRead`][pashe.hooks.NearRead]'s `sources` and a [`Circuit`][pashe.hooks.Circuit]'s `state`.
An [`Outcome`][pashe.hooks.Outcome]'s `name`, such as `app.users.get_user`, is the same for
every call to it, so it's a label too. The key isn't: keep it out of labels. A
[`Failure`][pashe.hooks.Failure]'s operation, such as `get` or `publish`, says what the cache was
doing. Its `error_type`, such as `httpx.ConnectError` for a function that failed, is a label too.

A near cache is a backend, not a cache, so it takes its own hooks for its reads and flushes. Give
it the same hooks as the cache on top of it: see
[Near cache](near-cache.md).

## Errors of a hook

A cache doesn't catch what its hooks raise. Such an error is a bug in the hook, and it fails
the call it was raised in.
