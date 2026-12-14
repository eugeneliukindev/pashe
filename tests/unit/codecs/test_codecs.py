"""Every codec and compressor reads back what it wrote, and says when it cannot."""

from __future__ import annotations

import enum
import importlib
import pickle
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal, TypedDict, override

import cramjam
import pytest

from pashe.codecs import BytesCodec, Codec, JSONCodec, PickleCodec
from pashe.compressors import GzipCompressor
from pashe.contrib.lz4 import LZ4Compressor
from pashe.contrib.msgspec import MsgspecJSONCodec, MsgspecMsgpackCodec
from pashe.contrib.pydantic import PydanticCodec
from pashe.contrib.zstd import ZstdCompressor
from pashe.errors import CodecError, CompressorError, InvalidOptionsError, MissingExtraError
from tests.harness.helpers import NewCache, RecordingHook, json_codecs

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.compressors import Compressor
    from pashe.hooks import ErrorEvent

type _Html = str
type _Pair = tuple[int, int]
type _Json = dict[str, _Json] | list[_Json] | str | int | float | bool | None

_SECRET = "a secret of 16+ bytes"
_JSON = [pytest.param(codec, id=type(codec).__name__.removesuffix("Codec").lower()) for codec in json_codecs()]
_TYPED = [
    pytest.param(MsgspecJSONCodec(), id="msgspec-json"),
    pytest.param(MsgspecMsgpackCodec(), id="msgspec-msgpack"),
    pytest.param(PydanticCodec(), id="pydantic"),
    pytest.param(PickleCodec(secret=_SECRET), id="pickle"),
]
_DATA = [*_JSON, *_TYPED[:3]]
_ALL = [*_JSON, *_TYPED]
_MSGSPEC = [
    pytest.param(MsgspecJSONCodec(), id="msgspec-json"),
    pytest.param(MsgspecMsgpackCodec(), id="msgspec-msgpack"),
]


class _Color(enum.StrEnum):
    RED = "red"


class UserDict(TypedDict):
    id: int
    name: str


class _Point(TypedDict):
    at: tuple[int, int]


@dataclass
class User:
    id: int
    name: str
    seen: datetime


@pytest.mark.parametrize("codec", _ALL)
@pytest.mark.parametrize(
    ("value", "type_"),
    [
        pytest.param({"id": 1, "name": "Ann"}, UserDict, id="typed-dict"),
        pytest.param([1, 2.5, "x", True, None], list, id="list-of-scalars"),
        pytest.param("plain", str, id="str"),
        pytest.param(42, int, id="int"),
    ],
)
def test_plain_values_read_back(
    codec: Codec,
    value: object,
    type_: type,
) -> None:
    assert codec.decode(codec.encode(value), type_) == value


@pytest.mark.parametrize("codec", _TYPED)
def test_typed_codecs_rebuild_the_type(codec: Codec) -> None:
    user = User(1, "Ann", datetime(2026, 11, 22, tzinfo=UTC))
    assert codec.decode(codec.encode(user), User) == user


def test_json_returns_what_the_parser_gives() -> None:
    codec = JSONCodec()
    decoded: object = codec.decode(codec.encode({"id": 1}), User)
    assert decoded == {"id": 1}


@pytest.mark.parametrize("codec", _ALL)
def test_broken_data_is_a_codec_error(codec: Codec) -> None:
    with pytest.raises(CodecError):
        codec.decode(b"\xff{not data", dict if any(codec in param.values for param in _JSON) else User)


@pytest.mark.parametrize("codec", _DATA)
def test_value_it_cannot_hold_is_a_codec_error(codec: Codec) -> None:
    with pytest.raises(CodecError):
        codec.encode(object())


@pytest.mark.parametrize("codec", _MSGSPEC)
def test_a_str_of_broken_utf8_is_a_codec_error(codec: Codec) -> None:
    broken = codec.encode("e")[:-1] + b"\xff"

    with pytest.raises(CodecError):
        codec.decode(broken, str)


@pytest.mark.parametrize(
    "form",
    [
        pytest.param(tuple[int, int], id="tuple"),
        pytest.param(set[int], id="set"),
        pytest.param(frozenset[str], id="frozenset"),
    ],
)
def test_json_refuses_a_generic_it_reads_back_as_a_list(form: object) -> None:
    with pytest.raises(InvalidOptionsError, match="back as another type"):
        JSONCodec().validate(form)


def test_json_refuses_what_a_type_alias_stands_for() -> None:
    with pytest.raises(InvalidOptionsError, match="reads tuple back"):
        JSONCodec().validate(_Pair)


@pytest.mark.parametrize("codec", _JSON)
def test_json_refuses_a_union_with_a_member_it_reads_back_as_another_type(codec: Codec) -> None:
    with pytest.raises(InvalidOptionsError, match="back as another type"):
        codec.validate(tuple[int] | None)


@pytest.mark.parametrize("codec", _JSON)
@pytest.mark.parametrize(
    ("form", "result"),
    [
        pytest.param(list[tuple[int, int]], [(1, 2)], id="tuple-in-a-list"),
        pytest.param(dict[str, frozenset[int]], {"a": frozenset([1])}, id="frozenset-in-a-dict"),
        pytest.param(_Point, _Point(at=(1, 2)), id="tuple-in-a-typed-dict"),
        pytest.param(dict[int, str], {1: "a"}, id="int-keys"),
    ],
)
def test_json_stores_no_result_it_reads_back_as_another_one(
    codec: Codec, form: object, result: object, new_cache: NewCache
) -> None:
    loads, errors = _calls_twice(new_cache, codec, form, result)

    assert loads == 2
    assert [type(event.error) for event in errors] == [CodecError, CodecError]


@pytest.mark.parametrize("codec", _JSON)
@pytest.mark.parametrize(
    "form",
    [
        pytest.param(dict[str, list[int]], id="dict-of-lists"),
        pytest.param(list[Any], id="list-of-any"),
        pytest.param(Literal["a", 1], id="literal"),
        pytest.param(UserDict, id="typed-dict"),
        pytest.param(_Json, id="recursive-alias"),
    ],
)
def test_json_takes_what_it_reads_back_as_it_is(codec: Codec, form: object) -> None:
    codec.validate(form)


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(b"", id="empty-bytes"),
        pytest.param(b"\xff\x00", id="bytes-of-no-text"),
        pytest.param(b"bytes:", id="bytes-like-the-mark"),
        pytest.param("", id="empty-str"),
        pytest.param("\u20ac", id="non-ascii-str"),
        pytest.param("bytes:", id="str-like-the-mark"),
    ],
)
def test_bytes_read_back_as_they_are(value: bytes | str) -> None:
    codec = BytesCodec()

    assert codec.decode(codec.encode(value), type(value)) == value


@pytest.mark.parametrize("form", [pytest.param(bytes, id="bytes"), pytest.param(str, id="str")])
def test_bytes_take_bytes_and_str(form: object) -> None:
    BytesCodec().validate(form)


@pytest.mark.parametrize(
    "form",
    [
        pytest.param(int, id="int"),
        pytest.param(bytes | str, id="union-of-bytes-and-str"),
        pytest.param(str | None, id="optional-str"),
        pytest.param(list[str], id="list-of-str"),
        pytest.param(_Html, id="alias-of-str"),
        pytest.param(_Color, id="str-enum"),
        pytest.param(bytearray, id="bytearray"),
        pytest.param(Any, id="any"),
        pytest.param(object, id="object"),
    ],
)
def test_bytes_refuse_every_other_type(form: object) -> None:
    with pytest.raises(InvalidOptionsError, match="BytesCodec stores bytes and str alone, not"):
        BytesCodec().validate(form)


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(1, id="int"),
        pytest.param(None, id="none"),
        pytest.param(["a"], id="list"),
        pytest.param("\ud800", id="lone-surrogate"),
    ],
)
def test_bytes_cannot_encode_what_is_no_text(value: object) -> None:
    with pytest.raises(CodecError, match=f"cannot encode {type(value).__name__} as bytes"):
        BytesCodec().encode(value)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b'"json"', id="json"),
        pytest.param(b"string:", id="another-mark"),
        pytest.param(b"bytes", id="mark-cut-short"),
        pytest.param(b"bytes:\xff", id="str-of-no-utf8"),
        pytest.param(b"\x93\x01", id="msgpack"),
    ],
)
def test_bytes_refuse_what_another_codec_stored(data: bytes) -> None:
    with pytest.raises(CodecError, match="not what BytesCodec stored"):
        BytesCodec().decode(data, str)


def test_pickle_rejects_what_it_cannot_pickle() -> None:
    with pytest.raises(CodecError):
        PickleCodec(secret=_SECRET).encode(lambda: None)


def test_pickle_never_unpickles_bytes_it_did_not_sign() -> None:
    signed = PickleCodec(secret=_SECRET).encode({"id": 1})
    middle = len(signed) // 2
    tampered = signed[:middle] + bytes([signed[middle] ^ 1]) + signed[middle + 1 :]
    with pytest.raises(CodecError, match="signature"):
        PickleCodec(secret=_SECRET).decode(tampered, dict)
    with pytest.raises(CodecError, match="signature"):
        PickleCodec(secret="another secret, 16+").decode(signed, dict)


def test_pickle_reads_what_an_old_secret_signed_and_signs_with_the_new_one() -> None:
    old, new = "the old secret of sixteen bytes", "the new secret of sixteen bytes"
    both = PickleCodec(secret=new, old_secrets=["another secret, 16+", old])

    read = both.decode(PickleCodec(secret=old).encode({"id": 1}), dict[str, int])
    signed = both.encode({"id": 2})

    assert read == {"id": 1}
    assert PickleCodec(secret=new).decode(signed, dict) == {"id": 2}
    with pytest.raises(CodecError, match="signature"):
        PickleCodec(secret=old).decode(signed, dict)


def test_pickle_needs_long_secrets() -> None:
    with pytest.raises(InvalidOptionsError):
        PickleCodec(secret="short")
    with pytest.raises(InvalidOptionsError, match=r"PickleCodec.old_secrets\[0\] needs at least 16 bytes"):
        PickleCodec(secret=_SECRET, old_secrets=["short"])
    with pytest.raises(TypeError, match=r"PickleCodec.old_secrets must be"):
        PickleCodec(secret=_SECRET, old_secrets=_SECRET)


@pytest.mark.parametrize(
    "compressor",
    [
        pytest.param(GzipCompressor(), id="gzip"),
        pytest.param(LZ4Compressor(), id="lz4"),
        pytest.param(ZstdCompressor(), id="zstd"),
    ],
)
def test_compressors_restore_and_reject(compressor: Compressor) -> None:
    data = b"pashe " * 100
    packed = compressor.compress(data)
    assert len(packed) < len(data)
    assert compressor.decompress(packed) == data
    with pytest.raises(CompressorError):
        compressor.decompress(b"not compressed")


def test_lz4_tells_what_is_too_long_for_it(monkeypatch: pytest.MonkeyPatch) -> None:
    def too_long(data: bytes) -> bytes:
        raise cramjam.CompressionError(len(data))

    monkeypatch.setattr(cramjam.lz4, "compress_block", too_long)

    with pytest.raises(CompressorError, match="cannot compress 5 bytes"):
        LZ4Compressor().compress(b"pashe")


@pytest.mark.parametrize(
    ("make", "message"),
    [
        pytest.param(lambda: GzipCompressor(level=10), "GzipCompressor.level is 10", id="gzip-level-too-high"),
        pytest.param(lambda: ZstdCompressor(level=23), "ZstdCompressor.level is 23", id="zstd-level-too-high"),
        pytest.param(
            lambda: GzipCompressor(min_bytes=-1), "GzipCompressor.min_bytes is -1", id="gzip-negative-min-bytes"
        ),
        pytest.param(lambda: LZ4Compressor(min_bytes=-1), "LZ4Compressor.min_bytes is -1", id="lz4-negative-min-bytes"),
        pytest.param(
            lambda: ZstdCompressor(min_bytes=-1), "ZstdCompressor.min_bytes is -1", id="zstd-negative-min-bytes"
        ),
    ],
)
def test_options_out_of_range_are_refused(make: Callable[[], object], message: str) -> None:
    with pytest.raises(InvalidOptionsError, match=message):
        make()


def test_pydantic_refuses_a_class_it_cannot_rebuild() -> None:
    with pytest.raises(InvalidOptionsError, match="cannot rebuild"):
        PydanticCodec().validate(list[_Plain])


@pytest.mark.parametrize("codec", _MSGSPEC)
def test_msgspec_refuses_a_type_it_supports_in_no_way(codec: Codec) -> None:
    with pytest.raises(InvalidOptionsError, match="cannot rebuild"):
        codec.validate(_Point | dict[str, int])


@pytest.mark.parametrize(
    ("module", "dependency", "extra"),
    [
        pytest.param("pashe.contrib.orjson", "meteorjson", "orjson", id="no-meteorjson"),
        pytest.param("pashe.contrib.msgspec", "msgspec", "msgspec", id="no-msgspec"),
        pytest.param("pashe.contrib.pydantic", "pydantic", "pydantic", id="no-pydantic"),
        pytest.param("pashe.contrib.fastapi", "fastapi", "fastapi", id="no-fastapi"),
        pytest.param("pashe.contrib.redis", "redis", "redis", id="no-redis"),
        pytest.param("pashe.contrib.psycopg", "psycopg_pool", "psycopg", id="no-psycopg-pool"),
        pytest.param("pashe.contrib.asyncpg", "asyncpg", "asyncpg", id="no-asyncpg"),
        pytest.param("pashe.contrib.nats", "nats", "nats", id="no-nats"),
        pytest.param("pashe.contrib.lz4", "cramjam", "lz4", id="no-cramjam"),
        pytest.param("pashe.contrib.cryptography", "cryptography.exceptions", "cryptography", id="no-cryptography"),
    ],
)
def test_missing_extra_says_how_to_install_it(
    monkeypatch: pytest.MonkeyPatch,
    module: str,
    dependency: str,
    extra: str,
) -> None:
    # None makes the import fail
    monkeypatch.setitem(sys.modules, dependency, None)
    monkeypatch.delitem(sys.modules, module, raising=False)
    with pytest.raises(MissingExtraError, match=rf'pip install "pashe\[{extra}\]"') as raised:
        importlib.import_module(module)
    assert (raised.value.extra, raised.value.name) == (extra, dependency)
    assert str(pickle.loads(pickle.dumps(raised.value))) == str(raised.value)  # noqa: S301 - our own bytes


@pytest.mark.parametrize("codec", _MSGSPEC)
def test_msgspec_stores_no_class_it_cannot_write(codec: Codec, new_cache: NewCache) -> None:
    loads, errors = _calls_twice(new_cache, codec, list[_Plain], [_Plain()])

    assert loads == 2
    assert [type(event.error) for event in errors] == [CodecError, CodecError]


@pytest.mark.parametrize("codec", [pytest.param(PickleCodec(secret=_SECRET), id="pickle")])
def test_an_object_with_no_equality_of_its_own_is_stored(codec: Codec, new_cache: NewCache) -> None:
    loads, errors = _calls_twice(new_cache, codec, _Plain, _Plain())

    assert (loads, errors) == (1, [])


def test_a_result_that_tells_nothing_is_checked_by_the_next_one(new_cache: NewCache) -> None:
    hook = RecordingHook()
    cache = new_cache(hooks=[hook])
    results = {1: [], 2: [(1, 2)]}

    @cache(ttl=60, key="pairs:{number}")
    def get_pairs(number: int) -> list[tuple[int, int]]:
        return results[number]

    get_pairs(1)
    get_pairs(2)

    assert [type(event.error) for event in hook.errors] == [CodecError]


def test_a_codec_reads_back_no_result_once_one_came_back_as_it_went(new_cache: NewCache) -> None:
    reads: list[bytes] = []

    class Counting(Codec):
        """JSONCodec in a field, as it takes no subclass: it counts what it reads back."""

        def __init__(self) -> None:
            self._json = JSONCodec()

        @override
        def encode(self, value: object, /) -> bytes:
            return self._json.encode(value)

        @override
        def decode[T](self, data: bytes, type_: type[T], /) -> T:
            reads.append(data)
            return self._json.decode(data, type_)

    cache = new_cache(codec=Counting())
    get = cache(ttl=60, key="n:{number}")(_number_list)
    for number in range(3):
        get(number)

    assert len(reads) == 1


@pytest.mark.parametrize(
    "codec_class",
    [pytest.param(MsgspecJSONCodec, id="msgspec-json"), pytest.param(MsgspecMsgpackCodec, id="msgspec-msgpack")],
)
def test_msgspec_rebuilds_a_class_of_yours_through_its_hooks(codec_class: type[MsgspecJSONCodec]) -> None:
    codec = codec_class(enc_hook=lambda value: value.name, dec_hook=lambda kind, value: kind(value))
    codec.validate(_Named)

    assert codec.decode(codec.encode(_Named("Ada")), _Named) == _Named("Ada")


class _Plain:
    """A class neither msgspec nor pydantic knows how to rebuild."""


class _Named:
    """A class msgspec does not know: only the hooks write it and rebuild it."""

    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    @override
    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Named) and other.name == self.name

    @override
    def __hash__(self) -> int:
        return hash(self.name)


def _number_list(number: int) -> list[int]:
    return [number]


def _calls_twice(
    new_cache: NewCache,
    codec: Codec,
    form: object,
    result: object,
) -> tuple[int, list[ErrorEvent]]:
    """How many times a function cached under codec loads in two calls, and what the hooks heard."""
    hook = RecordingHook()
    cache = new_cache(codec=codec, hooks=[hook])
    loads = 0

    def load() -> object:
        nonlocal loads
        loads += 1
        return result

    load.__annotations__["return"] = form
    cached = cache(ttl=60, key="one")(load)
    cached()
    cached()
    return loads, hook.errors
