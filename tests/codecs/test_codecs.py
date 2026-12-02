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

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.codecs import BytesCodec, Codec, JSONCodec, PickleCodec
from pashe.compressors import GzipCompressor
from pashe.contrib.lz4 import LZ4Compressor
from pashe.contrib.msgspec import MsgspecJSONCodec, MsgspecMsgpackCodec
from pashe.contrib.pydantic import PydanticCodec
from pashe.contrib.zstd import ZstdCompressor
from pashe.errors import CodecError, CompressorError, InvalidOptionsError, MissingExtraError
from tests.harness.helpers import RecordingHook, json_codecs

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.compressors import Compressor
    from pashe.hooks import Failure

_SECRET = "a secret of 16+ bytes"
_TYPED = [MsgspecJSONCodec(), MsgspecMsgpackCodec(), PydanticCodec(), PickleCodec(secret=_SECRET)]
_DATA = [*json_codecs(), *_TYPED[:3]]
_ALL = [*json_codecs(), *_TYPED]


class _Color(enum.StrEnum):
    RED = "red"


type _Html = str
type _Pair = tuple[int, int]
type _Json = dict[str, _Json] | list[_Json] | str | int | float | bool | None


@dataclass
class User:
    id: int
    name: str
    seen: datetime


class UserDict(TypedDict):
    id: int
    name: str


@pytest.mark.parametrize("codec", _ALL, ids=lambda codec: type(codec).__name__)
@pytest.mark.parametrize(
    ("value", "type_"),
    [
        ({"id": 1, "name": "Ann"}, UserDict),
        ([1, 2.5, "x", True, None], list),
        ("plain", str),
        (42, int),
    ],
)
def test_plain_values_read_back(
    codec: Codec,
    value: object,
    type_: type,
) -> None:
    assert codec.decode(codec.encode(value), type_) == value


@pytest.mark.parametrize("codec", _TYPED, ids=lambda codec: type(codec).__name__)
def test_typed_codecs_rebuild_the_type(codec: Codec) -> None:
    user = User(1, "Ann", datetime(2026, 11, 22, tzinfo=UTC))
    assert codec.decode(codec.encode(user), User) == user


def test_json_returns_what_the_parser_gives() -> None:
    codec = JSONCodec()
    decoded: object = codec.decode(codec.encode({"id": 1}), User)
    assert decoded == {"id": 1}


@pytest.mark.parametrize("codec", _ALL, ids=lambda codec: type(codec).__name__)
def test_broken_data_is_a_codec_error(codec: Codec) -> None:
    with pytest.raises(CodecError):
        codec.decode(b"\xff{not data", User if codec in _TYPED else dict)


@pytest.mark.parametrize("codec", _DATA, ids=lambda codec: type(codec).__name__)
def test_value_it_cannot_hold_is_a_codec_error(codec: Codec) -> None:
    with pytest.raises(CodecError):
        codec.encode(object())


@pytest.mark.parametrize("codec", [MsgspecJSONCodec(), MsgspecMsgpackCodec()], ids=lambda codec: type(codec).__name__)
def test_a_str_of_broken_utf8_is_a_codec_error(codec: Codec) -> None:
    broken = codec.encode("e")[:-1] + b"\xff"

    with pytest.raises(CodecError):
        codec.decode(broken, str)


@pytest.mark.parametrize("form", [tuple[int, int], set[int], frozenset[str]], ids=repr)
def test_json_refuses_a_generic_it_reads_back_as_a_list(form: object) -> None:
    with pytest.raises(InvalidOptionsError, match="back as another type"):
        JSONCodec().validate(form)


def test_json_refuses_what_a_type_alias_stands_for() -> None:
    with pytest.raises(InvalidOptionsError, match="reads tuple back"):
        JSONCodec().validate(_Pair)


class _Point(TypedDict):
    at: tuple[int, int]


@pytest.mark.parametrize("codec", json_codecs(), ids=lambda codec: type(codec).__name__)
def test_json_refuses_a_union_with_a_member_it_reads_back_as_another_type(codec: Codec) -> None:
    with pytest.raises(InvalidOptionsError, match="back as another type"):
        codec.validate(tuple[int] | None)


@pytest.mark.parametrize("codec", json_codecs(), ids=lambda codec: type(codec).__name__)
@pytest.mark.parametrize(
    ("form", "result"),
    [
        (list[tuple[int, int]], [(1, 2)]),
        (dict[str, frozenset[int]], {"a": frozenset([1])}),
        (_Point, _Point(at=(1, 2))),
        (dict[int, str], {1: "a"}),
    ],
    ids=["tuple in a list", "frozenset in a dict", "tuple in a TypedDict", "int keys"],
)
def test_json_stores_no_result_it_reads_back_as_another_one(codec: Codec, form: object, result: object) -> None:
    loads, failures = _calls_twice(codec, form, result)

    assert loads == 2
    assert [type(failure.error) for failure in failures] == [CodecError, CodecError]


@pytest.mark.parametrize("codec", json_codecs(), ids=lambda codec: type(codec).__name__)
@pytest.mark.parametrize("form", [dict[str, list[int]], list[Any], Literal["a", 1], UserDict, _Json], ids=repr)
def test_json_takes_what_it_reads_back_as_it_is(codec: Codec, form: object) -> None:
    codec.validate(form)


@pytest.mark.parametrize("value", [b"", b"\xff\x00", b"bytes:", "", "\u20ac", "bytes:"], ids=repr)
def test_bytes_read_back_as_they_are(value: bytes | str) -> None:
    codec = BytesCodec()

    assert codec.decode(codec.encode(value), type(value)) == value


@pytest.mark.parametrize("form", [bytes, str], ids=repr)
def test_bytes_take_bytes_and_str(form: object) -> None:
    BytesCodec().validate(form)


@pytest.mark.parametrize(
    "form", [int, bytes | str, str | None, list[str], _Html, _Color, bytearray, Any, object], ids=repr
)
def test_bytes_refuse_every_other_type(form: object) -> None:
    with pytest.raises(InvalidOptionsError, match="BytesCodec stores bytes and str alone, not"):
        BytesCodec().validate(form)


@pytest.mark.parametrize("value", [1, None, ["a"], "\ud800"], ids=repr)
def test_bytes_cannot_encode_what_is_no_text(value: object) -> None:
    with pytest.raises(CodecError, match=f"cannot encode {type(value).__name__} as bytes"):
        BytesCodec().encode(value)


@pytest.mark.parametrize("data", [b"", b'"json"', b"string:", b"bytes", b"bytes:\xff", b"\x93\x01"], ids=repr)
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

    read = both.decode(PickleCodec(secret=old).encode({"id": 1}), dict)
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
    "compressor", [GzipCompressor(), LZ4Compressor(), ZstdCompressor()], ids=lambda it: type(it).__name__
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
        (lambda: GzipCompressor(level=10), "GzipCompressor.level is 10"),
        (lambda: ZstdCompressor(level=23), "ZstdCompressor.level is 23"),
        (lambda: GzipCompressor(min_bytes=-1), "GzipCompressor.min_bytes is -1"),
        (lambda: LZ4Compressor(min_bytes=-1), "LZ4Compressor.min_bytes is -1"),
        (lambda: ZstdCompressor(min_bytes=-1), "ZstdCompressor.min_bytes is -1"),
    ],
)
def test_options_out_of_range_are_refused(make: Callable[[], object], message: str) -> None:
    with pytest.raises(InvalidOptionsError, match=message):
        make()


def test_pydantic_refuses_a_class_it_cannot_rebuild() -> None:
    with pytest.raises(InvalidOptionsError, match="cannot rebuild"):
        PydanticCodec().validate(list[_Plain])


@pytest.mark.parametrize("codec", [MsgspecJSONCodec(), MsgspecMsgpackCodec()], ids=lambda it: type(it).__name__)
def test_msgspec_refuses_a_type_it_supports_in_no_way(codec: Codec) -> None:
    with pytest.raises(InvalidOptionsError, match="cannot rebuild"):
        codec.validate(_Point | dict[str, int])


@pytest.mark.parametrize(
    ("module", "dependency", "extra"),
    [
        ("pashe.contrib.orjson", "orjson", "orjson"),
        ("pashe.contrib.msgspec", "msgspec", "msgspec"),
        ("pashe.contrib.pydantic", "pydantic", "pydantic"),
        ("pashe.contrib.fastapi", "fastapi", "fastapi"),
        ("pashe.contrib.redis", "redis", "redis"),
        ("pashe.contrib.psycopg", "psycopg_pool", "psycopg"),
        ("pashe.contrib.asyncpg", "asyncpg", "asyncpg"),
        ("pashe.contrib.nats", "nats", "nats"),
        ("pashe.contrib.lz4", "cramjam", "lz4"),
        ("pashe.contrib.cryptography", "cryptography.exceptions", "cryptography"),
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


class _Plain:
    """A class neither msgspec nor pydantic knows how to rebuild."""


@pytest.mark.parametrize("codec", [MsgspecJSONCodec(), MsgspecMsgpackCodec()], ids=lambda it: type(it).__name__)
def test_msgspec_stores_no_class_it_cannot_write(codec: Codec) -> None:
    loads, failures = _calls_twice(codec, list[_Plain], [_Plain()])

    assert loads == 2
    assert [type(failure.error) for failure in failures] == [CodecError, CodecError]


@pytest.mark.parametrize("codec", [PickleCodec(secret=_SECRET)], ids=lambda it: type(it).__name__)
def test_an_object_with_no_equality_of_its_own_is_stored(codec: Codec) -> None:
    loads, failures = _calls_twice(codec, _Plain, _Plain())

    assert (loads, failures) == (1, [])


def test_a_result_that_tells_nothing_is_checked_by_the_next_one() -> None:
    failures: list[Failure] = []
    cache = Cache(MemoryBackend(), hooks=[RecordingHook(failures=failures)])
    results = {1: [], 2: [(1, 2)]}

    @cache(ttl=60, key="pairs:{number}")
    def get_pairs(number: int) -> list[tuple[int, int]]:
        return results[number]

    get_pairs(1)
    get_pairs(2)

    assert [type(failure.error) for failure in failures] == [CodecError]


def test_a_codec_reads_back_no_result_once_one_came_back_as_it_went() -> None:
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

    cache = Cache(MemoryBackend(), codec=Counting())
    get = cache(ttl=60, key="n:{number}")(_number_list)
    for number in range(3):
        get(number)

    assert len(reads) == 1


def _number_list(number: int) -> list[int]:
    return [number]


def _calls_twice(
    codec: Codec,
    form: object,
    result: object,
) -> tuple[int, list[Failure]]:
    """How many times a function cached under codec loads in two calls, and what the hooks heard."""
    failures: list[Failure] = []
    cache = Cache(MemoryBackend(), codec=codec, hooks=[RecordingHook(failures=failures)])
    loads = 0

    def load() -> object:
        nonlocal loads
        loads += 1
        return result

    load.__annotations__["return"] = form
    cached = cache(ttl=60, key="one")(load)
    cached()
    cached()
    return loads, failures


@pytest.mark.parametrize("codec_class", [MsgspecJSONCodec, MsgspecMsgpackCodec], ids=lambda it: it.__name__)
def test_msgspec_rebuilds_a_class_of_yours_through_its_hooks(codec_class: type[MsgspecJSONCodec]) -> None:
    codec = codec_class(enc_hook=lambda value: value.name, dec_hook=lambda kind, value: kind(value))
    codec.validate(_Named)

    assert codec.decode(codec.encode(_Named("Ada")), _Named) == _Named("Ada")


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
