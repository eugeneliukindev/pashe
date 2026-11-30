# Stale

[`Stale`][pashe.options.Stale], from `pashe.options`, lets calls get a result past its TTL for a
while longer. Every window is off until you set it.

!!! abstract "API Reference"

    [`Stale`][pashe.options.Stale] -
    [`IfError`][pashe.options.IfError] -
    [`IfSlow`][pashe.options.IfSlow]

## Which window to take

| A call gets the stale result | Window | Who loads |
| --- | --- | --- |
| at once, while the result is refreshed | [`while_revalidate`](while-revalidate.md) | one caller, in the background |
| when the source fails | [`if_error`](if-error.md) | the call, which then gets the stale result |
| when the source is slow | [`if_slow`](if-slow.md) | the call, which stops waiting `after` a while |

Windows compose: set any of them on one function. Each starts at the end of the TTL.

## Storage time

A result is fresh for `ttl`. The backend keeps it longer, by the longest window of `Stale`, so
the stale result is still there when a call needs it. With `@cache(ttl=60,
stale=Stale(while_revalidate=30, if_error=IfError(stale_for=600)))`, the backend keeps it for
11 minutes: 60 seconds of the TTL, and 600 of the longest window.
