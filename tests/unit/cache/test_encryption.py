"""What a cache with a cipher leaves in its backend, and what it takes from there."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, override

import pytest

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend, AsyncNearCacheBackend, AsyncSQLiteBackend
from pashe.ciphers import Cipher
from pashe.codecs import BytesCodec, JSONCodec
from pashe.compressors import Compressor, GzipCompressor
from pashe.contrib.cryptography import AESCipher
from pashe.errors import BackendError, CipherError, CompressorError
from pashe.hooks import Operation
from pashe.options import Fallback
from tests.harness.helpers import RecordingHook

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pashe.codecs import Codec
    from tests.harness.helpers import NewAsyncCache

_SECRET = "a secret of sixteen bytes or more"
_NEW = "a new secret of sixteen bytes"
_EMAIL = "ada@example.com"


@pytest.mark.parametrize(
    "prefix",
    [
        pytest.param("", id="without-a-prefix"),
        pytest.param("shop:", id="with-a-prefix"),
    ],
)
async def test_a_value_is_unreadable_in_the_backend_and_read_by_the_next_call(prefix: str) -> None:
    backend, loads = AsyncMemoryBackend(), list[int]()
    get_email = _get_email(_cache(backend, prefix=prefix), loads)

    answers = [await get_email(1), await get_email(1)]

    raw = await backend.get(f"{prefix}user:1")
    assert raw is not None
    assert _EMAIL.encode() not in raw
    assert (answers, loads) == ([_EMAIL, _EMAIL], [1])


async def test_batches_and_values_are_encrypted_too() -> None:
    backend = AsyncMemoryBackend()
    cache = _cache(backend)
    sessions = cache.values("sessions", str, ttl=60)

    @cache.batch(ttl=60, key="item:{}")
    async def get_emails(user_ids: list[int]) -> dict[int, str]:
        return dict.fromkeys(user_ids, _EMAIL)

    await get_emails([1, 2])
    await sessions.set("a", _EMAIL)
    await sessions.add("b", _EMAIL)

    assert not any(_EMAIL.encode() in entry.value for entry in backend._entries.values())  # noqa: SLF001
    assert (await get_emails.get([1, 2]), await sessions.get("a")) == ({1: _EMAIL, 2: _EMAIL}, _EMAIL)
    assert await sessions.get("b") == _EMAIL


async def test_a_value_shrinks_before_it_is_encrypted() -> None:
    backend = AsyncMemoryBackend()
    cache = _cache(backend, compressor=GzipCompressor())

    @cache(ttl=60, key="page")
    async def get_page() -> str:
        return "pashe " * 10_000

    page = await get_page()

    raw = await backend.get("page")
    assert raw is not None
    assert len(raw) < len(page) / 100
    assert await get_page() == page


async def test_a_value_moved_to_another_key_is_a_miss() -> None:
    backend, hook, loads = AsyncMemoryBackend(), RecordingHook(), list[int]()
    get_email = _get_email(_cache(backend, hooks=[hook]), loads)
    await get_email(1)
    raw = await backend.get("user:1")
    assert raw is not None
    await backend.set("user:2", raw, ttl=60)

    answer = await get_email(2)

    assert (answer, loads) == (_EMAIL, [1, 2])
    assert [(event.operation, event.key) for event in hook.errors] == [(Operation.DECODE, "user:2")]
    assert isinstance(hook.errors[0].error, CipherError)


async def test_a_value_moved_to_the_prefix_of_another_cache_is_a_miss() -> None:
    backend, hook, loads = AsyncMemoryBackend(), RecordingHook(), list[int]()
    shop, blog = _cache(backend), _cache(backend, prefix="blog:", hooks=[hook])
    await _get_email(shop, loads)(1)
    # with the versions of the tags, which make it a miss alone
    for key, entry in list(backend._entries.items()):  # noqa: SLF001
        await backend.set(f"blog:{key}", entry.value, ttl=60)

    answer = await _get_email(blog, loads)(1)

    assert (answer, loads) == (_EMAIL, [1, 1])
    assert [event.operation for event in hook.errors] == [Operation.DECODE]


@pytest.mark.parametrize(
    "codec",
    [
        pytest.param(JSONCodec(), id="json"),
        pytest.param(BytesCodec(), id="bytes"),
    ],
)
@pytest.mark.parametrize(
    "turned",
    [
        pytest.param("on", id="turned-on"),
        pytest.param("off", id="turned-off"),
    ],
)
async def test_turning_the_cipher_on_or_off_makes_every_value_a_miss(
    new_async_cache: NewAsyncCache,
    codec: Codec,
    turned: str,
) -> None:
    loads = list[int]()
    with_it = new_async_cache(codec=codec, cipher=AESCipher(secret=_SECRET))
    without = new_async_cache(codec=codec)
    before, after = (without, with_it) if turned == "on" else (with_it, without)
    await _get_email(before, loads)(1)

    answer = await _get_email(after, loads)(1)

    assert (answer, loads) == (_EMAIL, [1, 1])


async def test_values_of_an_old_secret_are_read_after_it_is_changed(new_async_cache: NewAsyncCache) -> None:
    loads = list[int]()
    before = _get_email(new_async_cache(cipher=AESCipher(secret=_SECRET)), loads)
    after = _get_email(new_async_cache(cipher=AESCipher(secret=_NEW, old_secrets=[_SECRET])), loads)
    await before(1)

    answer = await after(1)

    assert (answer, loads) == (_EMAIL, [1])


async def test_values_of_a_secret_that_leaked_are_misses(new_async_cache: NewAsyncCache) -> None:
    loads = list[int]()
    before = _get_email(new_async_cache(cipher=AESCipher(secret=_SECRET)), loads)
    after = _get_email(new_async_cache(cipher=AESCipher(secret=_NEW)), loads)
    await before(1)

    answer = await after(1)

    assert (answer, loads) == (_EMAIL, [1, 1])


async def test_the_fallback_keeps_what_is_encrypted() -> None:
    fallback, loads = AsyncMemoryBackend(), list[int]()
    get_email = _get_email(_cache(_Down(), fallback=Fallback(fallback)), loads)

    answers = [await get_email(1), await get_email(1)]

    raw = await fallback.get("user:1")
    assert raw is not None
    assert _EMAIL.encode() not in raw
    assert (answers, loads) == ([_EMAIL, _EMAIL], [1])


@pytest.mark.filterwarnings("ignore::pashe.errors.OneProcessWarning")
async def test_a_copy_of_a_near_cache_is_encrypted() -> None:
    local, loads = AsyncMemoryBackend(), list[int]()
    near = AsyncNearCacheBackend(local, AsyncSQLiteBackend(":memory:"))
    cache = _cache(near)
    get_email = _get_email(cache, loads)
    await get_email(1)

    await get_email(1)

    raw = await local.get("user:1")
    await cache.close()
    assert raw is not None
    assert _EMAIL.encode() not in raw


class _TooLongToCompress(Compressor):
    @override
    def compress(self, data: bytes, /) -> bytes:
        msg = f"{len(data)} bytes"
        raise CompressorError(msg)

    @override
    def decompress(self, data: bytes, /) -> bytes:
        return data


class _TooLongToEncrypt(Cipher):
    @override
    def encrypt(self, data: bytes, context: bytes, /) -> bytes:
        msg = f"{len(data)} bytes for {context!r}"
        raise CipherError(msg)

    @override
    def decrypt(self, data: bytes, context: bytes, /) -> bytes:
        return data


@pytest.mark.parametrize(
    ("options", "error"),
    [
        pytest.param({"compressor": _TooLongToCompress()}, CompressorError, id="too-long-to-compress"),
        pytest.param({"cipher": _TooLongToEncrypt()}, CipherError, id="too-long-to-encrypt"),
    ],
)
async def test_a_value_too_long_for_a_part_is_answered_and_not_stored(options: Any, error: type[Exception]) -> None:
    backend, hook, loads = AsyncMemoryBackend(), RecordingHook(), list[int]()
    get_email = _get_email(AsyncCache(backend, hooks=[hook], **options), loads)

    answer = await get_email(1)

    assert (answer, await backend.get("user:1")) == (_EMAIL, None)
    assert [(event.operation, type(event.error)) for event in hook.errors] == [(Operation.ENCODE, error)]


class _Down(AsyncMemoryBackend):
    @override
    async def get_many(self, keys: Sequence[str], /) -> list[bytes | None]:
        msg = f"down: {keys}"
        raise BackendError(msg)


def _cache(backend: Any, **options: Any) -> AsyncCache:
    options.setdefault("cipher", AESCipher(secret=_SECRET))
    return AsyncCache(backend, **options)


def _get_email(cache: AsyncCache, loads: list[int]) -> Any:
    @cache(ttl=60, key="user:{user_id}")
    async def get_email(user_id: int) -> str:
        loads.append(user_id)
        return _EMAIL

    return get_email
