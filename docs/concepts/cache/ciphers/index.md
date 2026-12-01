# Ciphers

```python
from pashe.ciphers import NoOpCipher
from pashe.contrib.cryptography import AESCipher
```

A cipher makes the values unreadable in the backend: in Redis, in its backups and in its logs. Only a process with the
secret reads them.

You give a cipher to a cache as its [`cipher`][pashe.Cache(cipher)], or to [one function](../cached.md#cipher).

## Which cipher to take

| Cipher | Your values are |
| --- | --- |
| [`AESCipher`](aes.md) | personal, such as emails and documents, in a Redis others can read |
| [`NoOpCipher`](#noopcipher), the default | nobody's secret |
| [your own](cipher.md) | encrypted by a service of yours, or by another algorithm |

## `NoOpCipher`

[`NoOpCipher`][pashe.ciphers.NoOpCipher] encrypts nothing, and is what a cache has unless you give it one. Give it to a
function whose results nobody has to hide, in a cache that encrypts the others.

## Order

A result goes through the codec, then the compressor, then the cipher, and back the other way. Encrypted bytes don't
shrink, so the cipher is the last: give a compressor and a cipher together as you like.

## What it hides

| What | Is it hidden |
| --- | --- |
| the values, in the backend, in its [fallback](../fallback.md) and in a [near cache](../../backends/near-cache-backend/index.md) | yes |
| a value changed by someone who writes to Redis | it is a miss |
| a value moved to another key or prefix | it is a miss: each is encrypted for its own key |
| keys and tags | no: put personal parts of them in [digests](../key.md#digests) |
| the TTL, the tags' versions and the size of a value | no |
| an older value of the same key put back | no: it was encrypted for that key too |

It stands beside the password, the ACL and the TLS of Redis, not in their place: see
[Security](../../../deep-dive/security.md).
