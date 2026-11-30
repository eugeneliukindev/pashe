from __future__ import annotations

from typing import TYPE_CHECKING

from pashe._internal.cache.entry import Entry
from pashe._internal.keys.function import KeyFormat

if TYPE_CHECKING:
    from pytest_benchmark.fixture import BenchmarkFixture

_VERSIONS = (856716400446000000, 3045112904115639552)


def _entry() -> Entry:
    return Entry(
        stale_at=1764000300.0,
        load_seconds=0.25,
        not_found=False,
        compressed=False,
        type_fingerprint=2**63,
        payload=b'{"id":1,"name":"Ann"}',
    )


def test_the_key_and_tags_of_a_call(benchmark: BenchmarkFixture) -> None:
    def get_user(user_id: int, name: str) -> tuple[int, str]:
        return user_id, name

    key_format = KeyFormat(None, owner="Cache")
    tag_templates = key_format.parse_tags(["users", "user:{user_id}"])
    keys = key_format.entry_keys(get_user, key_format.parse_key("user:{user_id}:{name}"), tag_templates)
    benchmark.group = "entries: the key and the tags of a call"

    entry_key = benchmark(keys.entry_key, (1, "Ann"), {})

    assert entry_key.key == "user:1:Ann"


def test_pack(benchmark: BenchmarkFixture) -> None:
    entry = _entry()
    benchmark.group = "entries: pack an entry of 2 tags"

    raw = benchmark(entry.to_bytes, _VERSIONS)

    assert raw.endswith(entry.payload)


def test_unpack(benchmark: BenchmarkFixture) -> None:
    entry = _entry()
    raw = entry.to_bytes(_VERSIONS)
    benchmark.group = "entries: unpack an entry of 2 tags"

    read = benchmark(Entry.from_bytes, raw)

    assert read == (entry, _VERSIONS)
