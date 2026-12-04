# Sentry

[`SentryHook`][pashe.contrib.sentry.SentryHook] leaves every error a cache works around as a breadcrumb in Sentry.

!!! note ""

    Needs the [`sentry` extra](../../installation.md#metrics-and-errors).

## Basic usage

=== "Sync"

    ```python hl_lines="1-3 6"
    --8<-- "observability/sentry_sync.py"
    ```

=== "Async"

    ```python hl_lines="1-3 6"
    --8<-- "observability/sentry_async.py"
    ```

## Send each error as an event

Turn on [`capture_errors`][pashe.contrib.sentry.SentryHook(capture_errors)], and it also sends
every such error as its own event.

!!! warning "Leave it off unless you need it"

    While a backend is down, every cached call sends an event. An [error metric](prometheus.md) shows the same thing
    for free.

## Breadcrumbs

Such an error, like a backend that's down, raises nothing: the call is still answered. So no
Sentry event would ever show it. As a breadcrumb, it shows up in the next event your app sends,
such as the request's error, as a warning with
`pashe.operation` and `error.type`.

!!! note

    The call's key and the error's text are left out, since either one may name a user.
