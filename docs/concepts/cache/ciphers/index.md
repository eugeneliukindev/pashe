# Encryption

```python
from pashe.ciphers import NoOpCipher
from pashe.contrib.cryptography import AESCipher
```

A cipher makes the values unreadable in the backend: in Redis, in its backups and in its logs. Only a process with the
secret reads them. It's the last of three steps, after the codec and the compressor: see
[How it works](../index.md#how-it-works).

You give a cipher to a cache as its [`cipher`][pashe.Cache(cipher)], or to [one function](../options/index.md#encrypt-the-results-of-one-function).

## No encryption

[`NoOpCipher`][pashe.ciphers.NoOpCipher] encrypts nothing, and is what a cache has unless you give it one. Give it to a
function whose results nobody has to hide, in a cache that encrypts the others.

## What it hides

It hides the values, in the backend, in its [fallback](../fallback.md) and in a
[near cache](../../backends/near-cache-backend/index.md). A value someone changed in Redis is a miss. So is a value moved
to another key or prefix: each is encrypted for its own key.

It doesn't hide the TTL, the tags' versions or the size of a value. Nor does it notice an older value of the same key put
back: it was encrypted for that key too.

!!! warning "Keys and tags stay readable"

    Put their personal parts in [digests](../key.md#digests).

!!! note

    A cipher stands beside the password, the ACL and the TLS of Redis, not in their place: see
    [Security](../../../deep-dive/security.md).

## Choosing a cipher

- Your values are personal, such as emails and documents, in a Redis others can read: [`AESCipher`](aes.md).
- They're nobody's secret: [`NoOpCipher`](#no-encryption), the default.
- A service of yours or another algorithm encrypts them: [your own](cipher.md).
