from __future__ import annotations

from typing import TYPE_CHECKING

from pashe._internal.cache.entry import Entry
from pashe._internal.cache.wire import pack, unpack
from pashe._internal.keys import KeyFormat

if TYPE_CHECKING:
    from pytest_benchmark.fixture import BenchmarkFixture

_GENERATIONS = (856716400446000000, 3045112904115639552)


def _entry() -> Entry:
    return Entry(
        stale_at=1764000300.0,
        load_seconds=0.25,
        negative=False,
        compressed=False,
        type_fingerprint=2**63,
        tag_generations=_GENERATIONS,
        payload=b'{"id":1,"name":"Ann"}',
    )


def test_the_key_and_tags_of_a_call(benchmark: BenchmarkFixture) -> None:
    def get_user(user_id: int, name: str) -> tuple[int, str]:
        return user_id, name

    key_format = KeyFormat(None, owner="Cache")
    tag_templates = key_format.parse_tags(["users", "user:{user_id}"])
    keys = key_format.call_keys(get_user, key_format.parse_key("user:{user_id}:{name}"), tag_templates)
    benchmark.group = "entries: the key and the tags of a call"

    key_and_tags = benchmark(keys.key_and_tags, (1, "Ann"), {})

    assert key_and_tags.key == "user:1:Ann"


def test_pack(benchmark: BenchmarkFixture) -> None:
    entry = _entry()
    benchmark.group = "entries: pack an entry of 2 tags"

    raw = benchmark(pack, entry, _GENERATIONS)

    assert raw.endswith(entry.payload)


def test_unpack(benchmark: BenchmarkFixture) -> None:
    entry = _entry()
    raw = pack(entry, _GENERATIONS)
    benchmark.group = "entries: unpack an entry of 2 tags"

    read = benchmark(unpack, raw)

    assert read == entry
