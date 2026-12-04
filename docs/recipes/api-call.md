# Cache an API call

A partner's API is slow, fails now and then, and answers the same for minutes.

## Keep the last answer

A result is fresh for 10 minutes. When the partner fails, calls get the last answer for up to an hour. An answer that
there is no such thing is stored too, so it isn't asked for again:

=== "Sync"

    ```python hl_lines="3-5 20 27 30-31"
    --8<-- "shop/partner_sync.py"

    --8<-- "shop/partner_sync.use"
    ```

=== "Async"

    ```python hl_lines="3-5 20 27 30-31"
    --8<-- "shop/partner_async.py"

    --8<-- "shop/partner_async.use"
    ```

## What happens

1. Within 10 minutes of a load, a call gets the stored rate and the partner isn't asked.
2. After that, a call asks the partner. If it fails with a `ConnectionError`, the call gets the last rate.
3. A currency the partner doesn't know raises `NotFoundError`, for 10 minutes without asking again.

!!! warning "Name your client's errors in `on` of `IfError`"

    The default covers your own bugs too: a stale rate would hide them.

See [Stale](../concepts/cache/options/stale.md) and [NotFound](../concepts/cache/options/not-found.md).
