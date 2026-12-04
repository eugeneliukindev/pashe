# Backend errors

A server is down, refuses you, or can't hold what you give it.

## BackendError

The server can't be reached, or failed in a way the same call might get past later. A cached function works around it.
What you do by hand raises it. The error of the client is its `__cause__`.

```python hl_lines="5-7 10 13"
--8<-- "errors/backend_error.py"
```

## CircuitOpenError

```text
CircuitOpenError: the backend is skipped: it failed 5 times in a row
```

The [circuit breaker](../concepts/breakers/circuit-breaker.md) of the backend is open after failures in a row, so the
call skipped the server. It is a `BackendError`.

```python hl_lines="1-2 4 8"
--8<-- "errors/circuit_open.py"
```

## EntryTooLargeError

```text
EntryTooLargeError: 1048577 bytes do not fit into max_bytes 1048576
```

A value does not fit the backend even alone. A cached function answers with it, stores nothing, and tells `on_error`.

```python hl_lines="1-2 4 7"
--8<-- "errors/too_large.py"
```

## EntryTypeError

An entry holds data the operation cannot use, such as a count over a value that is not an integer.

```python hl_lines="1-2 4 8"
--8<-- "errors/wrong_type.py"
```

## CodecError

A value can't become bytes, or bytes a value of the type. A cached function answers without storing, and takes a stored
result it can't read for a miss.

```python hl_lines="1-2 5"
--8<-- "errors/codec_error.py"
```

## CompressorError

Bytes can't be compressed, or what was stored is not what the compressor made. A cached function answers without
storing, and takes such a result for a miss.

```python hl_lines="1-2 5"
--8<-- "errors/compressor_error.py"
```

## CipherError

A value was encrypted with another secret, changed since, or moved from another key. A cached function takes it for a
miss.

!!! tip "Many at once?"

    After a deploy, the secret was changed with nothing in
    [`old_secrets`](../concepts/cache/ciphers/aes.md#change-the-secret). With no deploy, somebody else writes to your
    Redis.

```python hl_lines="1-2 4 7"
--8<-- "errors/cipher_error.py"
```

## EntryError

What is stored under a key of the cache is not what the cache stores there: another service writes to the same keys. An
entry is a miss then. A key of a tag that holds no version raises, as no call can tell which entries are live: delete
that key, and give each service a [`prefix`](../concepts/cache/index.md#share-one-redis-between-services) of its own.

```python hl_lines="1-3 5-6 16"
--8<-- "errors/entry_error.py"
```

## redis-py: AuthenticationError and NoPermissionError

Redis refused the login, or the user of the client lacks a permission a command needs, such
as `EVALSHA` for locks or `SPUBLISH` for a sharded bus. No wait fixes it, so pashe doesn't
take it for an outage: it reaches the call instead of the fallback. Fix the password or the
ACL of the user. A near cache that meets it as it subscribes to its bus tells `on_error` with
`Operation.SUBSCRIBE` and tries again ever less often.

## psycopg: InvalidPassword and InsufficientPrivilege

Postgres refused the login, or the user may not use the table. No wait fixes it, so it reaches the call, as with Redis
above. asyncpg names them `InvalidPasswordError` and `InsufficientPrivilegeError`. The user of the pool needs `SELECT`,
`INSERT`, `UPDATE` and `DELETE` on the table, and `CREATE` on its schema for `create_table`.

## MissingExtraError

```text
MissingExtraError: pashe.contrib.redis needs the redis extra: pip install "pashe[redis]" or uv add "pashe[redis]"
```

A module of `pashe.contrib` was imported without its extra. The message is the command that installs it: see
[Installation](../installation.md#missing-extras).
