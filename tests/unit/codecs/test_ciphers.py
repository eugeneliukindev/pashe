"""A cipher reads back what it encrypted, for the same secret and context alone."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from pashe.ciphers import NoOpCipher
from pashe.contrib.cryptography import AESCipher
from pashe.errors import CipherError, InvalidOptionsError

if TYPE_CHECKING:
    from pashe.ciphers import Cipher

_OLD = "the old secret of sixteen bytes"
_NEW = "the new secret of sixteen bytes"


@pytest.mark.parametrize(
    "cipher", [pytest.param(AESCipher(secret=_OLD), id="aes"), pytest.param(NoOpCipher(), id="no-op")]
)
@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"ada@example.com", id="an-email"),
        pytest.param(bytes(100_000), id="a-hundred-kilobytes"),
    ],
)
def test_data_reads_back(cipher: Cipher, data: bytes) -> None:
    assert cipher.decrypt(cipher.encrypt(data, b"user:1"), b"user:1") == data


def test_the_same_data_is_never_encrypted_alike() -> None:
    cipher = AESCipher(secret=_OLD)

    first, second = cipher.encrypt(b"ada", b"user:1"), cipher.encrypt(b"ada", b"user:1")

    assert first != second
    assert len(first) == len(b"ada") + 28


def test_every_changed_byte_is_refused() -> None:
    cipher = AESCipher(secret=_OLD)
    encrypted = cipher.encrypt(b"ada", b"user:1")

    for index, byte in enumerate(encrypted):
        changed = encrypted[:index] + bytes([byte ^ 1]) + encrypted[index + 1 :]
        with pytest.raises(CipherError):
            cipher.decrypt(changed, b"user:1")


def test_data_cut_short_anywhere_is_refused() -> None:
    cipher = AESCipher(secret=_OLD)
    encrypted = cipher.encrypt(b"ada", b"user:1")

    for length in range(len(encrypted)):
        with pytest.raises(CipherError):
            cipher.decrypt(encrypted[:length], b"user:1")


def test_data_of_another_context_is_refused() -> None:
    cipher = AESCipher(secret=_OLD)

    with pytest.raises(CipherError, match="moved from another key"):
        cipher.decrypt(cipher.encrypt(b"ada", b"user:1"), b"user:2")


def test_data_of_another_secret_is_refused() -> None:
    with pytest.raises(CipherError, match="encrypted with another secret"):
        AESCipher(secret=_NEW).decrypt(AESCipher(secret=_OLD).encrypt(b"ada", b"user:1"), b"user:1")


def test_old_secrets_decrypt_and_never_encrypt() -> None:
    old, both = AESCipher(secret=_OLD), AESCipher(secret=_NEW, old_secrets=[_OLD])

    assert both.decrypt(old.encrypt(b"ada", b"user:1"), b"user:1") == b"ada"
    with pytest.raises(CipherError):
        old.decrypt(both.encrypt(b"ada", b"user:1"), b"user:1")


def test_a_secret_is_the_same_as_bytes() -> None:
    encrypted = AESCipher(secret=_OLD).encrypt(b"ada", b"user:1")

    assert AESCipher(secret=_OLD.encode()).decrypt(encrypted, b"user:1") == b"ada"


@pytest.mark.parametrize(
    ("options", "message"),
    [
        pytest.param({"secret": "short"}, "AESCipher.secret needs at least 16 bytes", id="the-secret"),
        pytest.param(
            {"secret": _NEW, "old_secrets": [_OLD, "short"]},
            r"AESCipher.old_secrets\[1\] needs at least 16 bytes",
            id="an-old-secret",
        ),
    ],
)
def test_a_short_secret_is_refused(options: Any, message: str) -> None:
    with pytest.raises(InvalidOptionsError, match=message):
        AESCipher(**options)


@pytest.mark.parametrize(
    ("options", "message"),
    [
        pytest.param({"secret": 1}, "AESCipher.secret must be", id="a-secret-of-no-text"),
        pytest.param(
            {"secret": _NEW, "old_secrets": _OLD}, "AESCipher.old_secrets must be", id="old-secrets-as-one-str"
        ),
        pytest.param(
            {"secret": _NEW, "old_secrets": [1]}, r"AESCipher.old_secrets\[0\] must be", id="an-old-secret-of-no-text"
        ),
    ],
)
def test_an_option_of_another_type_is_refused(options: Any, message: str) -> None:
    with pytest.raises(TypeError, match=message):
        AESCipher(**options)


def test_the_bytes_of_a_value_are_the_format_in_backends() -> None:
    """After the release these bytes lie in backends: another format would make every value a miss."""
    stored = bytes.fromhex("51505caa5cecd7db0cc8f7c658c3b1789d4632ff1bc48d394fa2409643344ee9a813c9f5ed61b4ac2b19fd")

    assert AESCipher(secret=_OLD).decrypt(stored, b"user:1") == b"ada@example.com"


def test_data_too_long_for_aes_is_told(monkeypatch: pytest.MonkeyPatch) -> None:
    class TooShort:
        def __init__(self, key: bytes) -> None:
            self.key = key

        def encrypt(self, *_: bytes) -> bytes:
            raise OverflowError

    monkeypatch.setattr("pashe.contrib.cryptography.AESGCMSIV", TooShort)

    with pytest.raises(CipherError, match="cannot encrypt 3 bytes"):
        AESCipher(secret=_OLD).encrypt(b"ada", b"user:1")
