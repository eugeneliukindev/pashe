# PickleCodec

Some objects no other codec can store. [`PickleCodec`][pashe.codecs.PickleCodec] can. It signs
every value with HMAC under its [`secret`][pashe.codecs.PickleCodec(secret)], so it never unpickles
bytes someone tampered with.

!!! abstract "API Reference"

    [`PickleCodec`][pashe.codecs.PickleCodec]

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
