"""Every codec and compressor reads back what it wrote, and says when it cannot."""

from __future__ import annotations

import enum
import importlib
import pickle
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal, TypedDict

import cramjam
import pytest

from pashe.codecs import BytesCodec, JSONCodec, PickleCodec
from pashe.compressors import GzipCompressor
from pashe.contrib.lz4 import LZ4Compressor
from pashe.contrib.msgspec import MsgspecJSONCodec, MsgspecMsgpackCodec
from pashe.contrib.pydantic import PydanticCodec
from pashe.contrib.zstd import ZstdCompressor
from pashe.errors import CodecError, CompressorError, InvalidOptionsError, MissingExtraError
from tests.harness.helpers import json_codecs

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe.codecs import Codec
    from pashe.compressors import Compressor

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
@pytest.mark.parametrize("form", [list[tuple[int, int]], dict[str, set[int]], tuple[int] | None, _Point], ids=repr)
def test_json_refuses_what_it_reads_back_as_another_type_at_any_depth(codec: Codec, form: object) -> None:
    with pytest.raises(InvalidOptionsError, match="back as another type"):
        codec.validate(form)


@pytest.mark.parametrize("codec", json_codecs(), ids=lambda codec: type(codec).__name__)
def test_json_refuses_a_dict_of_keys_it_reads_back_as_str(codec: Codec) -> None:
    with pytest.raises(InvalidOptionsError, match="reads the keys of dict"):
        codec.validate(dict[int, str])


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


@pytest.mark.parametrize(
    "codec", [MsgspecJSONCodec(), MsgspecMsgpackCodec(), PydanticCodec()], ids=lambda it: type(it).__name__
)
def test_a_typed_codec_refuses_a_class_it_cannot_rebuild(codec: Codec) -> None:
    with pytest.raises(InvalidOptionsError, match="cannot rebuild"):
        codec.validate(_Plain)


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
