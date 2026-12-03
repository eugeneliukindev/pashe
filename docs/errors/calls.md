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

```python hl_lines="15"
--8<-- "errors/not_found.py"
```

## LoadTimeoutError

```text
LoadTimeoutError: the load of 'user:7' ran past its timeout of 2.0s
```

The call waited for a place under `Load(max_at_once=...)` and for its load longer than
`Load(timeout=...)`, so its load was cancelled. Give the function `Stale(if_error=...)`, and
a stale result answers instead. A timeout far over your source's usual time means it hangs:
see [`timeout`](../concepts/cache/options/load.md#stop-a-load-that-hangs).

```python hl_lines="19"
--8<-- "errors/load_timed_out.py"
```

## RateLimitedError

```text
RateLimitedError: rate limited, retry after 18.351s
```

The call is over its limit. Its `retry_after_seconds` is what you put in a `Retry-After` header. See
[RateLimiter](../concepts/rate-limiter/index.md).

```python hl_lines="11"
--8<-- "errors/rate_limited.py"
```

## LockTimeoutError

```text
LockTimeoutError: the lock 'report' stayed busy for 5.0s
```

Someone else held the lock for the whole `timeout` of the wait. See [`timeout`](../concepts/locks.md#wait-for-a-lock).

```python hl_lines="9"
--8<-- "errors/lock_timeout.py"
```

## LockLostError

```text
LockLostError: the lock 'report' expired
```

The lock expired while its block was running, so someone else may hold it now. pashe extends a lock every third of its
`ttl`, and tries again after a failed extension while the lock still holds, so you lose it only when Redis was
unreachable for most of its `ttl`. Give the lock a longer `ttl`, and make the block's work safe to run twice.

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

That's on purpose. An entry remembers the shape of the type it was stored as: its classes
and fields. When the shape changes, the entry turns into a miss and refreshes, instead of
decoding into the wrong shape.

## Another caller sees a changed result

With `Stampede(share_loads=True)`, the default, callers that miss the same key at once share
one load, so they get the same object. Copy a result before you change it, or pass
`stampede=Stampede(share_loads=False)` for that function.

```python hl_lines="23"
--8<-- "errors/shared_object.py"
```
