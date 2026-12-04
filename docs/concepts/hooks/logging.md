# Logging

[`LoggingHook`][pashe.hooks.LoggingHook] logs every error a cache works around, so you notice a
[backend that's down](../../concepts.md#the-backend-fails).

## Basic usage

=== "Sync"

    ```python hl_lines="3-5 7-8 10"
    --8<-- "observability/logging_hook_sync.py"
    ```

=== "Async"

    ```python hl_lines="3-5 7-8"
    --8<-- "observability/logging_hook_async.py"
    ```

## Records

It logs every error the cache works around as a warning, with the traceback. It writes to the
`pashe` logger, or to the [`logger`][pashe.hooks.LoggingHook(logger)] you pass. Each record has the
extra fields `pashe_operation` and `pashe_key`, for structured logs.

!!! note

    Without the hook, pashe logs nothing.

## One warning per call

!!! warning "A backend that's down logs a warning on every call"

    Every cached call hits it. Filter or rate-limit the records in your app's logging, or count them with
    [metrics](prometheus.md) instead.
