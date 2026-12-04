# Pickle

```python
from pashe.codecs import PickleCodec
```

Some objects of Python fit no other codec.
[`PickleCodec`][pashe.codecs.PickleCodec] stores any object of Python.

!!! danger "PickleCodec runs code from the backend"

    Unpickling runs whatever code the bytes ask for, so keep its [secret](#sign-the-values) out of Redis: see
    [Security](../../../deep-dive/security.md). It's also the slowest to encode. Use it only for objects no other codec
    can store.

## Basic usage

Give it to the cache as its `codec`, with a `secret`:

=== "Sync"

    ```python hl_lines="5-7 29 38"
    --8<-- "codecs/pickle_sync.py"

    --8<-- "codecs/pickle_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 32-34 43"
    --8<-- "codecs/pickle_async.py"

    --8<-- "codecs/pickle_async.use"
    ```

## Sign the values

[`secret`][pashe.codecs.PickleCodec(secret)] signs every value with HMAC, so the codec never unpickles bytes someone
tampered with: 16 bytes or more, kept out of Redis.

!!! warning "An object of an ORM loses its session"

    It comes back with what was loaded, and an attribute that loads lazily has no session to load from: see
    [ORM objects](types.md#orm-objects).

## Change the secret

To change the secret, put the one before it in [`old_secrets`][pashe.codecs.PickleCodec(old_secrets)]. Values are signed
under the new one, and those of the old one are still read:

=== "Sync"

    ```python hl_lines="5-7 31-33"
    --8<-- "codecs/rotate_sync.py"

    --8<-- "codecs/rotate_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 34-36"
    --8<-- "codecs/rotate_async.py"

    --8<-- "codecs/rotate_async.use"
    ```

Remove the old one past your longest TTL.

!!! note "While you deploy"

    A process with no new secret yet takes what the others store for a miss.

!!! danger "A secret that leaked has no place here"

    Whoever has it can sign code that your processes run. Change it with no `old_secrets`, and every value is a miss.
