# AES

[`AESCipher`][pashe.contrib.cryptography.AESCipher] encrypts values with AES-256-GCM-SIV.

!!! note ""

    Needs the [`cryptography` extra](../../../installation.md#codecs-compression-and-encryption).

## Basic usage

=== "Sync"

    ```python hl_lines="5-7 29"
    --8<-- "ciphers/aes_sync.py"

    --8<-- "ciphers/aes_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 32"
    --8<-- "ciphers/aes_async.py"

    --8<-- "ciphers/aes_async.use"
    ```

A value is 28 bytes longer. One it can't decrypt, such as one encrypted with another secret, is a miss, and the hooks
hear of a [`CipherError`](../../../errors/backends.md#ciphererror).

## Make a secret

[`secret`][pashe.contrib.cryptography.AESCipher(secret)] is what values are encrypted with: 16 random bytes or more, the
same in every process. Keep it out of Redis. Make one with `python -c "import secrets; print(secrets.token_hex(32))"`.

## Change the secret

To change the secret, put the one before it in [`old_secrets`][pashe.contrib.cryptography.AESCipher(old_secrets)].
Values are encrypted with the new one, and those of the old one are still read:

=== "Sync"

    ```python hl_lines="5-7 31-33"
    --8<-- "ciphers/rotate_sync.py"

    --8<-- "ciphers/rotate_sync.use"
    ```

=== "Async"

    ```python hl_lines="7-9 34-36"
    --8<-- "ciphers/rotate_async.py"

    --8<-- "ciphers/rotate_async.use"
    ```

Remove the old one past your longest TTL.

!!! note "While you deploy"

    A process with no new secret yet takes what the others store for a miss.

!!! warning "A secret that leaked has no place here"

    Whoever has it may have written values of their own. Change it with no `old_secrets`, and every value is a miss.
