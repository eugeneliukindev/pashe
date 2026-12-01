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

## AuthenticationError and NoPermissionError of redis-py

Redis refused the login, or the user of the client lacks a permission a command needs, such
as `EVALSHA` for locks or `SPUBLISH` for a sharded bus. No wait fixes it, so pashe doesn't
take it for an outage: it reaches the call instead of the fallback. Fix the password or the
ACL of the user. A near cache that meets it while it follows its bus tells `on_error` with
`Operation.LISTEN` and tries again ever less often.

## MissingExtraError

A module of `pashe.contrib` was imported without its extra. The message is the command that installs it: see
[Installation](../installation.md#missing-extras).
