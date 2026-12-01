"""A function, a batch and values take a codec, a compressor and a cipher of their own, in place of the cache's."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, override

import pytest

from pashe import Cache
from pashe.ciphers import NoOpCipher
from pashe.codecs import BytesCodec, Codec, JSONCodec, PickleCodec
from pashe.compressors import GzipCompressor, NoOpCompressor
from pashe.contrib.cryptography import AESCipher
from pashe.errors import InvalidOptionsError
from tests.harness.helpers import call

if TYPE_CHECKING:
    from pashe.backends import AsyncMemoryBackend, MemoryBackend
    from tests.harness.helpers import Side

_PAGE = "<h1>Kettle</h1>" * 100
_JSON = f'"{_PAGE}"'.encode()
_BYTES = f"bytes:{_PAGE}".encode()
_GZIP = GzipCompressor(min_bytes=0)
_AES = AESCipher(secret="a secret of sixteen bytes or more")


class _Falsy(Codec):
    """A codec of a user with a length, such as a table of no rules yet."""

    def __len__(self) -> int:
        return 0

    @override
    def encode(self, value: object, /) -> bytes:
        return b"falsy"

    @override
    def decode[T](self, data: bytes, type_: type[T], /) -> T:
        return type_()


async def _payload(backend: MemoryBackend | AsyncMemoryBackend, key: str) -> bytes:
    raw = await call(backend.get, key)
    assert raw is not None
    return bytes(raw.partition(b"\n")[2])


async def _store(side: Side, kind: str, backend: Any, options: Any, override: Any) -> tuple[bytes, object]:
    """What a cache with options keeps of a page stored with override, and what it reads back."""
    cache: Any = side.new_cache(backend, **options)
    if kind == "values":
        values = cache.values("page", str, ttl=60, **override)
        await call(values.set, "1", _PAGE)
        return await _payload(backend, "page:1"), await call(values.get, "1")
    if kind == "batch":

        def get_pages(ids: list[int]) -> dict[int, str]:
            return dict.fromkeys(ids, _PAGE)

        async def aget_pages(ids: list[int]) -> dict[int, str]:
            return dict.fromkeys(ids, _PAGE)

        batch = cache.batch(ttl=60, key="page:{}", **override)(get_pages if isinstance(cache, Cache) else aget_pages)
        await call(batch, [1])
        found: dict[int, str] = await call(batch.get, [1])
        return await _payload(backend, "page:1"), found[1]

    def get_page() -> str:
        return _PAGE

    async def aget_page() -> str:
        return _PAGE

    function = cache(ttl=60, key="page:1", **override)(get_page if isinstance(cache, Cache) else aget_page)
    await call(function)
    return await _payload(backend, "page:1"), await call(function.get)


@pytest.mark.parametrize("kind", ["function", "batch", "values"])
@pytest.mark.parametrize(
    ("options", "override", "stored"),
    [
        ({}, {"codec": BytesCodec()}, _BYTES),
        ({"codec": BytesCodec()}, {}, _BYTES),
        ({"codec": BytesCodec()}, {"codec": JSONCodec()}, _JSON),
        ({}, {"compressor": _GZIP}, _GZIP.compress(_JSON)),
        ({"compressor": _GZIP}, {"compressor": NoOpCompressor()}, _JSON),
        ({"cipher": _AES}, {"cipher": NoOpCipher()}, _JSON),
        ({"compressor": _GZIP}, {"codec": BytesCodec()}, _GZIP.compress(_BYTES)),
    ],
    ids=["codec", "codec of the cache", "codec over it", "compressor", "no compressor", "no cipher", "codec alone"],
)
async def test_a_part_given_to_a_function_takes_the_place_of_the_one_of_the_cache(
    side: Side,
    kind: str,
    options: Any,
    override: Any,
    stored: bytes,
) -> None:
    payload, read = await _store(side, kind, side.memory(), options, override)

    assert (payload, read) == (stored, _PAGE)


@pytest.mark.parametrize("kind", ["function", "batch", "values"])
async def test_a_function_is_encrypted_alone(side: Side, kind: str) -> None:
    payload, read = await _store(side, kind, side.memory(), {}, {"cipher": _AES})

    assert _AES.decrypt(payload, b"page:1") == _JSON
    assert read == _PAGE


async def test_functions_of_one_cache_each_keep_their_own(side: Side) -> None:
    backend = side.memory()
    cache = side.new_cache(backend)
    pages, users = cache.values("page", bytes, ttl=60, codec=BytesCodec()), cache.values("user", dict, ttl=60)

    await call(pages.set, "1", b"\xff")
    await call(users.set, "1", {"id": 1})

    assert (await call(pages.get, "1"), await call(users.get, "1")) == (b"\xff", {"id": 1})


def test_the_codec_of_the_function_takes_its_type(side: Side) -> None:
    cache = side.new_cache(side.memory())

    cache.values("tags", set, ttl=60, codec=PickleCodec(secret="a secret of sixteen bytes"))
    with pytest.raises(InvalidOptionsError, match="BytesCodec stores bytes and str alone, not dict"):
        cache.values("user", dict, ttl=60, codec=BytesCodec())


@pytest.mark.parametrize("option", ["codec", "compressor", "cipher"])
@pytest.mark.parametrize("make", ["values", "batch", "__call__"])
def test_a_part_of_another_type_is_refused(side: Side, option: str, make: str) -> None:
    cache = side.new_cache(side.memory())
    arguments = ("page", str) if make == "values" else ()

    with pytest.raises(TypeError, match=f"{option} must be"):
        getattr(cache, make)(*arguments, ttl=60, **{option: "gzip"})


async def test_a_part_that_is_false_is_not_taken_for_a_missing_one(side: Side) -> None:
    payload, _ = await _store(side, "values", side.memory(), {"codec": _Falsy()}, {})
    overridden, _ = await _store(side, "values", side.memory(), {}, {"codec": _Falsy()})

    assert payload == overridden == b"falsy"


@pytest.mark.parametrize("option", ["codec", "compressor", "cipher"])
async def test_none_is_the_default_of_the_cache(side: Side, option: str) -> None:
    payload, read = await _store(side, "function", side.memory(), {option: None}, {option: None})

    assert (payload, read) == (_JSON, _PAGE)
