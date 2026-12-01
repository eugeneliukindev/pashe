# Errors of backends

A server is down, refuses you, or can't hold what you give it.

## BackendError

The server can't be reached, or failed in a way the same call might get past later. A cached function works around it.
What you do by hand raises it. The error of the client is its `__cause__`.

```python
--8<-- "errors/backend_error.py"
```

## CircuitOpenError

The breaker of the backend is open after failures in a row, so the call skipped the server. It is a `BackendError`.
See [CircuitBreaker](../concepts/backends/circuit-breaker/index.md).

```python
--8<-- "errors/circuit_open.py"
```

## ValueTooLargeError

A value does not fit the backend even alone. A cached function answers with it, stores nothing, and tells `on_error`.

```python
--8<-- "errors/too_large.py"
```

## WrongTypeError

An entry holds data the operation cannot use, such as a count over a value that is not an integer.

```python
--8<-- "errors/wrong_type.py"
```

## CodecError

A value can't become bytes, or bytes a value of the type. A cached function answers without storing, and takes a stored
result it can't read for a miss.

```python
--8<-- "errors/codec_error.py"
```

## CompressorError

Bytes can't be compressed, or what was stored is not what the compressor made. A cached function answers without storing,
and takes such a result for a miss.

```python
--8<-- "errors/compressor_error.py"
```

## CipherError

A value was encrypted with another secret, changed since, or moved from another key. A cached function takes it for a
miss. Many at once after a deploy? The secret was changed with nothing in
[`old_secrets`](../concepts/cache/ciphers/aes.md#old_secrets). Many at once with no deploy? Somebody else writes to your
Redis.

```python
--8<-- "errors/cipher_error.py"
```

## EntryError

What is kept under a key of the cache is not what the cache stores there: another service writes to the same keys. An
entry is a miss then. What is no version under the key of a tag is raised, as no call can tell which entries are live:
delete that key, and give each service a [`prefix`](../concepts/cache/index.md#prefix) of its own.

```python
--8<-- "errors/entry_error.py"
```

## AuthenticationError and NoPermissionError of redis-py

Redis refused the login, or the user of the client lacks a permission a command needs, such
as `EVALSHA` for locks or `SPUBLISH` for a sharded bus. No wait fixes it, so pashe doesn't
take it for an outage: it reaches the call instead of the fallback. Fix the password or the
ACL of the user. A near cache that meets it while it is subscribed to its bus tells `on_error` with
`Operation.SUBSCRIBE` and tries again ever less often.

## InvalidPassword and InsufficientPrivilege of psycopg

Postgres refused the login, or the user may not use the table. No wait fixes it, so it reaches the call, as with Redis
above. asyncpg names them `InvalidPasswordError` and `InsufficientPrivilegeError`. The user of the pool needs `SELECT`,
`INSERT`, `UPDATE` and `DELETE` on the table, and `CREATE` on its schema for `create_table`.

## MissingExtraError

A module of `pashe.contrib` was imported without its extra. The message is the command that installs it: see
[Installation](../installation.md#missing-extras).
