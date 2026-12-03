# Usage errors

You meet these while you write code: pashe checks a function when you decorate it and an option when you make it, so a
mistake fails at import and not in production. Each heading is a text of an error. The comment in the code says what
works.

## InvalidOptionsError

[`InvalidOptionsError`][pashe.errors.InvalidOptionsError] is what an option that can't work
raises, and a `ValueError` too. Its text names the option, what you gave and what it takes.

## argument 'filters' is a dict: pass key= with a template

Without a template, the key is the function's name and the `repr` of its arguments. That
`repr` reads the same in every process only for `str`, `int`, `float`, `bool`, `None`,
`date`, `time`, `datetime`, `UUID`, `Decimal` and enums of those. Name the part that matters,
or hash the whole argument:

```python hl_lines="13"
--8<-- "errors/key_dict.py"
```

This works:

```python hl_lines="1-2"
--8<-- "troubleshooting/keys.py"
```

## a value of User has no stable text for a key

A template field without a digest, such as `{user}`, accepts the same types as the default
key. An object's text may be its memory address, so every call would store its own entry. Name
a plain part of it, like `{user.id}`. Better yet, pass the id to the cached function.

```python hl_lines="12"
--8<-- "errors/key_object.py"
```

## 'user:{usr_id}' names {usr_id}: get_user has no such parameter

pashe checks a template when you decorate the function: every field has to name one of the
function's parameters. Fix the name, for example to `{user_id}`.

```python hl_lines="9"
--8<-- "errors/key_unknown.py"
```

## 'user:{email:hmac}' uses hmac: give the cache a hmac_key

`hmac` signs a part of a key, so it needs a secret. Give the cache a `hmac_key` of 16 bytes or more: see
[Digests](../concepts/cache/key.md#digests).

```python hl_lines="9"
--8<-- "errors/key_hmac.py"
```

## a lambda would share its keys: pass key=

The default key is the name of the function, and every lambda of a module has the same one.

```python hl_lines="8"
--8<-- "errors/key_lambda.py"
```

## tag '__all' starts with '__'

Keys and tags that start with `__` are the cache's own: the versions of its tags, locks and rate limits.
Name yours without the two underscores.

```python hl_lines="9"
--8<-- "errors/tag_own.py"
```

## JSONCodec reads User back as another type

The default `JSONCodec` reads back only what JSON can hold. So if a function returns a dataclass or a model, the
decorator refuses it. A tuple or a dataclass inside a list it finds on the first result instead: that result isn't
stored, and `on_error` gets a `CodecError` with this text. Return a `TypedDict`, or give the cache a codec
that rebuilds types from the return annotation: `MsgspecJSONCodec`, `MsgspecMsgpackCodec` or
`PydanticCodec`. See [Recommended setup](../concepts/recommended.md).

```python hl_lines="17"
--8<-- "errors/type_json.py"
```

## get_user is annotated with User, which is not defined yet

The cache reads a function's annotations when it decorates it, so it knows which type to
rebuild. Define or import the class above the function, and not only under `TYPE_CHECKING`: see
[Imports under TYPE_CHECKING](../concepts/cache/codecs/types.md#imports-under-type_checking).

```python hl_lines="10"
--8<-- "errors/type_undefined.py"
```

## get_user is not async: cache it with Cache

`AsyncCache` caches `async def` functions, and `Cache` caches `def` ones. If you decorate a
function of the other side, the decorator refuses it. Why so early? Awaiting a sync result, or
calling an async one without awaiting it, would fail later and less clearly.

```python hl_lines="8"
--8<-- "errors/side.py"
```

## ttl is 0 and no Stale window is set

`ttl=0` keeps a result only for its stale windows. Without any window, nothing would ever be
stored. Give the function a positive `ttl`, or a stale window such as `Stale(while_revalidate=30)`.

```python hl_lines="9"
--8<-- "errors/ttl_zero.py"
```

## Load.timeout is 2: a def load cannot be stopped in its thread

Only `AsyncCache` takes `Load(timeout=...)`: Python can't stop a thread from outside it. On
`Cache`, give the source a timeout of its own, such as the `timeout` of its HTTP client.

```python hl_lines="10"
--8<-- "errors/load_timeout.py"
```

## NotFound.on names 1 errors and NotFound.ttl is 0

An error stored as an answer needs to know for how long. Set both.

```python hl_lines="5"
--8<-- "errors/negative_ttl.py"
```

## Fallback.backend is the backend of the cache

A fallback answers while the backend fails, so it needs a backend of its own.

```python hl_lines="9"
--8<-- "errors/fallback_same.py"
```

## redis: a backend needs a client without decode_responses

A backend stores bytes, and the codec decides what they mean. Create the client without
`decode_responses=True`, which is what `Redis.from_url(url)` does by default.

```python hl_lines="7"
--8<-- "errors/redis_decode.py"
```

## redis: a backend needs a client with socket_timeout

Without a timeout, a call to a Redis that hangs waits as long as Redis hangs. No error comes,
so neither the fallback nor a `CircuitBreaker` steps in. Give the client a timeout, such as
`Redis.from_url(url, socket_timeout=1)`. A redis-py 8 client has a 5 second timeout unless you
pass `socket_timeout=None`. Before version 8, a client has none.

```python hl_lines="7"
--8<-- "errors/redis_timeout.py"
```

## relation "pashe_cache" does not exist

The table of a [`PsycopgBackend`](../concepts/backends/postgres-backend.md) was never created: psycopg raises
`UndefinedTable`, asyncpg `UndefinedTableError`. Call
[`create_table`](../concepts/backends/postgres-backend.md#create_table) when the application starts, or write the table
in a migration.

```python hl_lines="11"
--8<-- "errors/postgres_table.py"
```

## MemcachedBackend cannot find its keys: delete_all needs a subclass of ScanningBackend

`delete_all` scans the keys of the backend, and memcached can't list them, nor can a near
cache. Use `cache.invalidate_all()`: the entries are misses at once, and go with their TTL.

```python hl_lines="7"
--8<-- "errors/delete_all.py"
```

## Cache is closed: a closed one opens no more, make a new one

A cache, locks or a rate limiter refuse every call after their `close()`, and a closed one opens no more, as a client of
httpx. A call after the application stopped, such as from a task that outlived its lifespan, raises it: end the task
before the lifespan ends, or make a new cache.

```python hl_lines="8"
--8<-- "errors/closed.py"
```

## OneProcessWarning

An option that shares across processes was given a backend that lives in one: it works, and only here. Give it a
shared backend, or silence the warning if your service is one process, as in tests.

```python hl_lines="10"
--8<-- "errors/one_process.py"
```
