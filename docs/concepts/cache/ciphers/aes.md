# AESCipher

[`AESCipher`][pashe.contrib.cryptography.AESCipher] encrypts values with AES-256-GCM-SIV.

| | |
| --- | --- |
| Import | `from pashe.contrib.cryptography import AESCipher` |
| Needs | the `cryptography` extra |

## Basic usage

=== "Sync"

    ```python hl_lines="29"
    --8<-- "ciphers/aes_sync.py"

    --8<-- "ciphers/aes_sync.use"
    ```

=== "Async"

    ```python hl_lines="32"
    --8<-- "ciphers/aes_async.py"

    --8<-- "ciphers/aes_async.use"
    ```

A value is 28 bytes longer. One that was changed, moved to another key or encrypted with another secret is a miss, and
the hooks hear of a [`CipherError`](../../../errors/backends.md#ciphererror).

## Parameters

### `secret`

[`secret`][pashe.contrib.cryptography.AESCipher(secret)] is what values are encrypted with: 16 random bytes or more, the
same in every process. Keep it out of Redis. Make one with `python -c "import secrets; print(secrets.token_hex(32))"`.

### `old_secrets`

To change the secret, put the one before it in [`old_secrets`][pashe.contrib.cryptography.AESCipher(old_secrets)]. Values
are encrypted with the new one, and those of the old one are still read:

=== "Sync"

    ```python hl_lines="33"
    --8<-- "ciphers/rotate_sync.py"

    --8<-- "ciphers/rotate_sync.use"
    ```

=== "Async"

    ```python hl_lines="36"
    --8<-- "ciphers/rotate_async.py"

    --8<-- "ciphers/rotate_async.use"
    ```

Remove the old one past your longest TTL. While you deploy, a process with no new secret yet takes what the others store
for a miss.

!!! warning "A secret that leaked has no place here"

    Whoever has it may have written values of their own. Change it with no `old_secrets`, and every value is a miss.
