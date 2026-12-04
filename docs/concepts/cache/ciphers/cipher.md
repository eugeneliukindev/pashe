# Custom cipher

```python
from pashe.ciphers import Cipher
from pashe.errors import CipherError
```

[`Cipher`][pashe.ciphers.Cipher] is the base class of a cipher of your own.

## Basic usage

Subclass it and write its two methods:

=== "Sync"

    ```python hl_lines="8-11 34 49"
    --8<-- "ciphers/custom_sync.py"

    --8<-- "ciphers/custom_sync.use"
    ```

=== "Async"

    ```python hl_lines="9-12 36 51"
    --8<-- "ciphers/custom_async.py"

    --8<-- "ciphers/custom_async.use"
    ```

## Implement the methods

[`encrypt`][pashe.ciphers.Cipher.encrypt] and [`decrypt`][pashe.ciphers.Cipher.decrypt] both get the `key` of the
entry: give it to your algorithm, so a value is read under that key alone. What can't be decrypted raises
[`CipherError`](../../../errors/backends.md#ciphererror), and the call takes it for a miss.

!!! warning "Don't ask the network on every call"

    The methods run on every call, in an event loop too, so a cipher that asks a service over the network holds it up.
    Fetch the key once, and encrypt with it here.
