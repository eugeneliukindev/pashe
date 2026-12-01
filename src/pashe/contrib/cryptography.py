"""AES through the cryptography package: the cryptography extra."""

from __future__ import annotations

import hashlib
import hmac
import os
from typing import TYPE_CHECKING, Final, final, override

from pashe._internal.checks import parse_secret, validate_type
from pashe.ciphers import Cipher
from pashe.errors import CipherError, MissingExtraError

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCMSIV
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "cryptography", name=error.name) from error

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = ["AESCipher"]

_AES_KEY: Final = b"pashe AES-256-GCM-SIV"  # so one secret makes another key here than in a codec or in keys
_NONCE_BYTES: Final = 12


@final
class AESCipher(Cipher):
    """AES-256-GCM-SIV: nobody without the secret reads a value, changes it or moves it to another key.

    Every value is 28 bytes longer. The key of AES is made from the secret. It hides values alone:
    keys, tags, TTLs and sizes stay readable, and an older value of the same key can be put back.

    Examples:
        A value moved to another key is refused:

        >>> from pashe.contrib.cryptography import AESCipher
        >>> cipher = AESCipher(secret="a secret of sixteen bytes or more")
        >>> cipher.decrypt(cipher.encrypt(b"ada@example.com", b"user:1"), b"user:2")
        Traceback (most recent call last):
        ...
        pashe.errors.CipherError: encrypted with another secret, changed, or moved from another key
    """

    __slots__ = ("_key", "_old_keys")

    def __init__(
        self,
        *,
        secret: str | bytes,
        old_secrets: Sequence[str | bytes] = (),
    ) -> None:
        """Create the cipher.

        Args:
            secret: what values are encrypted with, the same for every cache that reads the backend
                and kept out of it; at least 16 bytes, random: it is no password.
            old_secrets: the ones before it: values encrypted with them are still read. Remove one past the
                longest TTL; leave out one that leaked, and every value encrypted with it is a miss.

        Raises:
            TypeError: an argument is not of the type its annotation names.
            InvalidOptionsError: a secret is shorter than 16 bytes.
            UnsupportedAlgorithm: of cryptography, whose OpenSSL is older than 3.2.

        Examples:
            >>> from pashe.contrib.cryptography import AESCipher
            >>> old, new = "the old secret of sixteen bytes", "the new secret of sixteen bytes"
            >>> data = AESCipher(secret=old).encrypt(b"ada", b"user:1")
            >>> AESCipher(secret=new, old_secrets=[old]).decrypt(data, b"user:1")
            b'ada'
        """
        validate_type("AESCipher.old_secrets", old_secrets, list | tuple)

        self._key = _aes_key(parse_secret("AESCipher.secret", secret))
        self._old_keys = [
            _aes_key(parse_secret(f"AESCipher.old_secrets[{index}]", old_secret))
            for index, old_secret in enumerate(old_secrets)
        ]

    @override
    def encrypt(self, data: bytes, context: bytes, /) -> bytes:
        nonce = os.urandom(_NONCE_BYTES)
        try:
            return nonce + self._key.encrypt(nonce, data, context)
        except OverflowError as error:
            msg = f"AES-GCM-SIV cannot encrypt {len(data)} bytes"
            raise CipherError(msg) from error

    @override
    def decrypt(self, data: bytes, context: bytes, /) -> bytes:
        nonce, encrypted = data[:_NONCE_BYTES], data[_NONCE_BYTES:]

        for key in (self._key, *self._old_keys):  # noqa: WPS327 - "try the next one" is said, not left to the reader
            try:
                return key.decrypt(nonce, encrypted, context)
            except (InvalidTag, ValueError):
                continue  # not this key: try the next one

        msg = "encrypted with another secret, changed, or moved from another key"
        raise CipherError(msg)


def _aes_key(secret: bytes) -> AESGCMSIV:
    """AES-256 takes 32 bytes, and a secret is of any length."""
    return AESGCMSIV(hmac.digest(secret, _AES_KEY, hashlib.sha256))
