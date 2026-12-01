# PickleCodec

```python
from pashe.codecs import PickleCodec
```

[`PickleCodec`][pashe.codecs.PickleCodec] stores any object of Python.

## Basic usage

It signs
every value with HMAC under its [`secret`][pashe.codecs.PickleCodec(secret)], so it never unpickles
bytes someone tampered with.

=== "Sync"

    ```python hl_lines="29 38"
    --8<-- "codecs/pickle_sync.py"

    --8<-- "codecs/pickle_sync.use"
    ```

=== "Async"

    ```python hl_lines="43"
    --8<-- "codecs/pickle_async.py"

    --8<-- "codecs/pickle_async.use"
    ```

!!! danger "PickleCodec runs code from the backend"

    Unpickling runs whatever code the bytes ask for. `PickleCodec` signs every value and refuses
    one that was tampered with, so keep its secret out of Redis: see
    [Security](../../../deep-dive/security.md). It's also the slowest to encode. Use it only for objects
    no other codec can store.

## Parameters

| Name | What it is |
| --- | --- |
| [`secret`][pashe.codecs.PickleCodec(secret)] | signs every value: 16 bytes or more, kept out of Redis |
