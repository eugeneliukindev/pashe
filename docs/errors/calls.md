# Call errors

A call raises these while your service runs, and each has an answer. [Error handling](handling.md) tells what a call
raises and what it works around.

## NotFoundError

```text
NotFoundError: 'user:7' was not found
```

The function raised one of the errors in `NotFound.on`, either now or when the answer was
cached. When it has just loaded, the function's error is the `__cause__`. A cached "not
found" has none.

```python hl_lines="1-4 6 15"
--8<-- "errors/not_found.py"
```

## LoadTimeoutError

```text
LoadTimeoutError: the load of 'user:7' ran past its timeout of 2.0s
```

The call waited for a place under `Load(max_at_once=...)` and for its load longer than
`Load(timeout=...)`, so its load was cancelled. A timeout far over your source's usual time means it hangs: see
[Stop a load that hangs](../concepts/cache/options/load.md#stop-a-load-that-hangs).

!!! tip

    Give the function `Stale(if_error=...)`, and a stale result answers instead.

```python hl_lines="3-6 8 19"
--8<-- "errors/load_timed_out.py"
```

## RateLimitedError

```text
RateLimitedError: rate limited, retry after 18.351s
```

The call is over its [rate limit](../concepts/rate-limiter/index.md). Its `retry_after_seconds` is what you put in a
`Retry-After` header.

```python hl_lines="1-4 6-7 11"
--8<-- "errors/rate_limited.py"
```

## LockTimeoutError

```text
LockTimeoutError: the lock 'report' stayed busy for 5.0s
```

Someone else held the lock for the whole [`timeout`](../concepts/locks.md#wait-for-a-lock) of the wait.

```python hl_lines="1-3 5 9"
--8<-- "errors/lock_timeout.py"
```

## LockLostError

```text
LockLostError: the lock 'report' expired
```

The lock expired while its block was running, so someone else may hold it now: see
[Lost locks](../concepts/locks.md#lost-locks). Give the lock a longer `ttl`.

!!! warning "Make the block safe to run twice"

    A lost lock means another holder may run the same work at once.

??? info "Why a held lock expires at all"

    pashe extends a lock every third of its `ttl`, and tries again after a failed extension while the lock still holds.
    So you lose it only when Redis was unreachable for most of its `ttl`.

### LockLoss

A [`LockLoss`][pashe.errors.LockLoss] is its [`reason`][pashe.errors.LockLostError]: `LockLoss.EXPIRED`, the backend no
longer had the lock, or `LockLoss.NOT_EXTENDED`, the backend failed to extend it, with its
error as the `__cause__`.

## LoadLimitError

```text
LoadLimitError: every load slot is taken
```

`Load.max_at_once` is reached, and a stale result could answer the call instead. With a
stale window, the cache answers with that result. Without one, the call waits for a slot
instead of raising.

## An old entry is a miss after a deploy

That's on purpose: an entry of a type that changed shape is a miss, never read into the wrong shape. See
[Types](../concepts.md#types).

## Another caller sees a changed result

Callers that miss the same key at once share one [load](../concepts/cache/options/stampede.md), so they get the same
object.

!!! warning "Copy a result before you change it"

    Or pass `stampede=Stampede(share_loads=False)` for that function.

```python hl_lines="4-5 7 25"
--8<-- "errors/shared_object.py"
```
