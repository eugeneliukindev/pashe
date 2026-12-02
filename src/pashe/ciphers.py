"""What makes the stored bytes unreadable without a secret; AESCipher is in pashe.contrib.cryptography."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import final, override

__all__ = ["Cipher", "NoOpCipher"]


class Cipher(ABC):
    """Encrypts the bytes of a value, after the codec and the compressor, and decrypts them; it knows nothing of values.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.contrib.cryptography import AESCipher
        >>> cache = Cache(MemoryBackend(), cipher=AESCipher(secret="a secret of sixteen bytes or more"))
    """

    __slots__ = ()

    @abstractmethod
    def encrypt(self, payload: bytes, key: bytes, /) -> bytes:
        """Return payload unreadable without the secret.

        Args:
            payload: the bytes to hide.
            key: the key of the entry payload is stored under: decrypt takes the bytes only with the
                same one, so a value moved to another key is refused. It is not hidden and not in the bytes.

        Returns:
            The bytes that decrypt reads back.

        Raises:
            CipherError: payload cannot be encrypted, as too long; its value is not stored.

        Examples:
            >>> from pashe.contrib.cryptography import AESCipher
            >>> cipher = AESCipher(secret="a secret of sixteen bytes or more")
            >>> b"ada@example.com" in cipher.encrypt(b"ada@example.com", b"user:1")
            False
        """
        raise NotImplementedError

    @abstractmethod
    def decrypt(self, payload: bytes, key: bytes, /) -> bytes:
        """Return the bytes encrypt was given.

        Args:
            payload: the bytes encrypt made.
            key: the one encrypt was given.

        Returns:
            The bytes encrypt hid.

        Raises:
            CipherError: payload was made with another secret or under another key, or was changed since.

        Examples:
            >>> from pashe.contrib.cryptography import AESCipher
            >>> cipher = AESCipher(secret="a secret of sixteen bytes or more")
            >>> cipher.decrypt(cipher.encrypt(b"ada@example.com", b"user:1"), b"user:1")
            b'ada@example.com'
        """
        raise NotImplementedError


@final
class NoOpCipher(Cipher):
    """Stores the bytes as they are: what a cache has unless it is given a cipher.

    Examples:
        >>> from pashe.ciphers import NoOpCipher
        >>> NoOpCipher().encrypt(b"pashe", b"user:1")
        b'pashe'
    """

    __slots__ = ()

    @override
    def encrypt(self, payload: bytes, key: bytes, /) -> bytes:
        return payload

    @override
    def decrypt(self, payload: bytes, key: bytes, /) -> bytes:
        # what another cache encrypted then fails in the codec: a miss
        return payload
