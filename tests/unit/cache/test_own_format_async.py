"""A function, a batch and values take a codec, a compressor and a cipher of their own, in place of the cache's."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, override

import pytest

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.ciphers import NoOpCipher
from pashe.codecs import BytesCodec, Codec, JSONCodec, PickleCodec
from pashe.compressors import GzipCompressor, NoOpCompressor
from pashe.contrib.cryptography import AESCipher
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from tests.harness.helpers import NewAsyncCache

_PAGE = "<h1>Kettle</h1>" * 100
_JSON = f'"{_PAGE}"'.encode()
_BYTES = f"bytes:{_PAGE}".encode()
_GZIP = GzipCompressor(min_bytes=0)
_AES = AESCipher(secret="a secret of sixteen bytes or more")


@pytest.mark.parametrize(
    "kind",
    [
        pytest.param("function", id="function"),
        pytest.param("batch", id="batch"),
        pytest.param("values", id="values"),
    ],
)
@pytest.mark.parametrize(
    ("options", "override", "stored"),
    [
        pytest.param({}, {"codec": BytesCodec()}, _BYTES, id="codec-of-the-function"),
        pytest.param({"codec": BytesCodec()}, {}, _BYTES, id="codec-of-the-cache-when-the-function-has-none"),
        pytest.param({"codec": BytesCodec()}, {"codec": JSONCodec()}, _JSON, id="codec-of-the-function-over-the-cache"),
        pytest.param({}, {"compressor": _GZIP}, _GZIP.compress(_JSON), id="compressor-of-the-function"),
        pytest.param({"compressor": _GZIP}, {"compressor": NoOpCompressor()}, _JSON, id="no-compressor-over-the-cache"),
        pytest.param({"cipher": _AES}, {"cipher": NoOpCipher()}, _JSON, id="no-cipher-over-the-cache"),
        pytest.param(
            {"compressor": _GZIP},
            {"codec": BytesCodec()},
            _GZIP.compress(_BYTES),
            id="codec-alone-keeps-the-compressor-of-the-cache",
        ),
    ],
)
async def test_a_part_given_to_a_function_takes_the_place_of_the_one_of_the_cache(
    kind: str,
    options: Any,
    override: Any,
    stored: bytes,
) -> None:
    payload, read = await _store(kind, AsyncMemoryBackend(), options, override)

    assert (payload, read) == (stored, _PAGE)


@pytest.mark.parametrize(
    "kind",
    [
        pytest.param("function", id="function"),
        pytest.param("batch", id="batch"),
        pytest.param("values", id="values"),
    ],
)
async def test_a_function_is_encrypted_alone(kind: str) -> None:
    payload, read = await _store(kind, AsyncMemoryBackend(), {}, {"cipher": _AES})

    assert _AES.decrypt(payload, b"page:1") == _JSON
    assert read == _PAGE


async def test_functions_of_one_cache_each_keep_their_own(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()
    pages = cache.values("page", bytes, ttl=60, codec=BytesCodec())
    users = cache.values("user", dict[str, int], ttl=60)

    await pages.set("1", b"\xff")
    await users.set("1", {"id": 1})

    assert (await pages.get("1"), await users.get("1")) == (b"\xff", {"id": 1})


async def test_the_codec_of_the_function_takes_its_type(new_async_cache: NewAsyncCache) -> None:
    cache = new_async_cache()

    cache.values("tags", set, ttl=60, codec=PickleCodec(secret="a secret of sixteen bytes"))
    with pytest.raises(InvalidOptionsError, match="BytesCodec stores bytes and str alone, not dict"):
        cache.values("user", dict, ttl=60, codec=BytesCodec())


async def test_a_part_that_is_false_is_not_taken_for_a_missing_one() -> None:
    payload, _ = await _store("values", AsyncMemoryBackend(), {"codec": _Falsy()}, {})
    overridden, _ = await _store("values", AsyncMemoryBackend(), {}, {"codec": _Falsy()})

    assert payload == overridden == b"falsy"


@pytest.mark.parametrize(
    "option",
    [
        pytest.param("codec", id="codec"),
        pytest.param("compressor", id="compressor"),
        pytest.param("cipher", id="cipher"),
    ],
)
async def test_none_is_the_default_of_the_cache(option: str) -> None:
    payload, read = await _store("function", AsyncMemoryBackend(), {option: None}, {option: None})

    assert (payload, read) == (_JSON, _PAGE)


class _Falsy(Codec):
    """A codec of a user with a length, such as a table of no rules yet; it stores the page of these tests alone."""

    @override
    def encode(self, value: object, /) -> bytes:
        return b"falsy"

    @override
    def decode[T](self, data: bytes, type_: type[T], /) -> T:
        page: T = _PAGE  # type: ignore[assignment]  # the one value these tests store
        return page

    def __len__(self) -> int:
        return 0


async def _payload(backend: AsyncMemoryBackend, key: str) -> bytes:
    raw = await backend.get(key)
    assert raw is not None
    return raw.partition(b"\n")[2]


async def _store(kind: str, backend: AsyncMemoryBackend, options: Any, override: Any) -> tuple[bytes, object]:
    """What a cache with options keeps of a page stored with override, and what it reads back."""
    cache = AsyncCache(backend, **options)
    if kind == "values":
        values = cache.values("page", str, ttl=60, **override)
        await values.set("1", _PAGE)
        return await _payload(backend, "page:1"), await values.get("1")
    if kind == "batch":

        async def get_pages(ids: list[int]) -> dict[int, str]:
            return dict.fromkeys(ids, _PAGE)

        batch = cache.batch(ttl=60, key="page:{}", **override)(get_pages)
        await batch([1])
        found = await batch.get([1])
        return await _payload(backend, "page:1"), found[1]

    async def get_page() -> str:
        return _PAGE

    function = cache(ttl=60, key="page:1", **override)(get_page)
    await function()
    return await _payload(backend, "page:1"), await function.get()
