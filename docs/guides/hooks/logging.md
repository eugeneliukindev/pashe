# LoggingHook

[`LoggingHook`][pashe.hooks.LoggingHook] logs every error a cache works around.
When its backend fails, a cache calls the function and raises nothing. That's good for your
users, but it means nobody notices a backend that's down. Give the cache this
hook, or your own `on_error`.

## Basic usage

=== "Sync"

    ```python hl_lines="7-8"
    --8<-- "observability/logging_hook_sync.py"
    ```

=== "Async"

    ```python hl_lines="7-8"
    --8<-- "observability/logging_hook_async.py"
    ```

## Parameters

- [`logger`][pashe.hooks.LoggingHook(logger)]: where it writes: the `pashe` logger by default. See
  [Records](#records).

## Records

It logs every error the cache works around as a warning, with the traceback. It writes to the
`pashe` logger, or to the [`logger`][pashe.hooks.LoggingHook(logger)] you pass. Each record has the
extra fields `pashe_operation` and `pashe_key`, for structured logs. Without the hook, pashe logs
nothing.

## One warning per call

Every cached call hits the backend that's down, so every call logs a warning. Filter or
rate-limit them in your app's logging, or count them with metrics instead.
