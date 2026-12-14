"""Digests in the templates of keys and tags: {name:blake2b}, {name:sha256} and {name:hmac}."""

from __future__ import annotations

import datetime as dt
import enum
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from pashe._internal.keys.template import canonical_bytes
from pashe.errors import InvalidOptionsError
from tests.harness.helpers import RecordingHook

if TYPE_CHECKING:
    from pashe.hooks import CallEvent
    from tests.harness.helpers import NewCache, NewLocks

_SECRET = "a secret of sixteen bytes or more"
_DIGEST_HEX = 32  # 128 bits


class _Color(enum.Enum):
    RED = "red"


def test_the_digests_differ_and_have_one_length(new_cache: NewCache) -> None:
    cache = new_cache(hmac_key=_SECRET)
    digests = {spec: cache.format(f"{{0:{spec}}}", "ada@example.com") for spec in ("blake2b", "sha256", "hmac")}
    assert len(set(digests.values())) == len(digests)
    assert all(len(digest) == _DIGEST_HEX for digest in digests.values())
    other = new_cache(hmac_key="another secret of sixteen bytes")
    assert other.format("{0:hmac}", "ada@example.com") != digests["hmac"]
    assert other.format("{0:blake2b}", "ada@example.com") == digests["blake2b"]


def test_a_template_is_checked_when_decorated(new_cache: NewCache) -> None:
    cache = new_cache()

    def get_user(email: str) -> str:
        return email

    with pytest.raises(InvalidOptionsError, match="hmac_key"):
        cache(ttl=60, key="user:{email:hmac}")(get_user)
    with pytest.raises(InvalidOptionsError, match="hsah"):
        cache(ttl=60, key="user:{email:hsah}")(get_user)
    with pytest.raises(InvalidOptionsError, match="hsah"):
        cache(ttl=60, tags=["user:{email:hsah}"])(get_user)
    with pytest.raises(InvalidOptionsError, match="hsah"):
        cache.batch(ttl=60, key="user:{:hsah}")(lambda _: {})
    with pytest.raises(InvalidOptionsError, match="16 bytes"):
        new_cache(hmac_key="short")


def test_a_template_names_only_parameters(new_cache: NewCache, new_locks: NewLocks) -> None:
    cache = new_cache()

    def get_user(user: dict[str, int], email: str) -> str:
        return f"{user['id']}:{email}"

    with pytest.raises(InvalidOptionsError, match="usr_id"):
        cache(ttl=60, key="user:{usr_id}")(get_user)
    with pytest.raises(InvalidOptionsError, match="usr_id"):
        cache(ttl=60, key="user:{email}", tags=["user:{usr_id}"])(get_user)
    with pytest.raises(InvalidOptionsError, match=r"\{0\}"):
        cache(ttl=60, key="user:{0}")(get_user)
    with pytest.raises(InvalidOptionsError, match="usr_id"):
        new_locks().locked(ttl=30, key="user:{usr_id}")(get_user)
    cached = cache(ttl=60, key="user:{user[id]}:{email:blake2b}", tags=["user:{user[id]}"])(get_user)
    assert cached({"id": 1}, "ada@example.com") == "1:ada@example.com"


def test_format_specs_of_str_format_stay(new_cache: NewCache) -> None:
    cache = new_cache()
    assert cache.format("price:{0:.2f}:{1:x}:{2:>4}", 1.5, 255, "a") == "price:1.50:ff:   a"


def test_a_batch_hashes_its_items(new_cache: NewCache) -> None:
    hook = RecordingHook()
    cache = new_cache(hooks=[hook])

    @cache.batch(ttl=60, key="query:{:blake2b}")
    def run(queries: list[str]) -> dict[str, int]:
        return {query: len(query) for query in queries}

    assert run(["coffee", "tea"]) == {"coffee": 6, "tea": 3}
    assert all(len(key.removeprefix("query:")) == _DIGEST_HEX for key in _keys(hook.events))


def test_the_canonical_form_of_standard_types(new_cache: NewCache) -> None:
    cache = new_cache()
    some = _Filters(colors={"red", "blue"}, since=dt.date(2026, 11, 22))
    same = _Filters(colors={"blue", "red"}, since=dt.date(2026, 11, 22))
    assert cache.format("{0:blake2b}", some) == cache.format("{0:blake2b}", same)
    assert cache.format("{0:blake2b}", _Color.RED) == cache.format("{0:blake2b}", "red")
    assert cache.format("{0:blake2b}", uuid.UUID(int=1)) == cache.format("{0:blake2b}", str(uuid.UUID(int=1)))
    with pytest.raises(TypeError, match="no canonical form"):
        cache.format("{0:blake2b}", object())


def test_the_default_key_suggests_a_digest(new_cache: NewCache) -> None:
    cache = new_cache()

    @cache(ttl=60)
    def search(filters: dict[str, int]) -> int:
        return len(filters)

    with pytest.raises(TypeError, match=r"\{filters:blake2b\}"):
        search({"size": 3})


def test_a_digest_refuses_a_cycle(new_cache: NewCache) -> None:
    cache = new_cache()
    team = _Team("core", [_Team("infra")])
    assert cache.format("{0:blake2b}", team) == cache.format(
        "{0:blake2b}", {"name": "core", "members": [{"name": "infra", "members": []}]}
    )
    team.members.append(team)
    with pytest.raises(TypeError, match="Circular"):
        cache.format("{0:blake2b}", team)


def test_a_plain_field_takes_only_stable_text(new_cache: NewCache) -> None:
    cache = new_cache()
    day = dt.date(2026, 11, 22)
    assert cache.format("{0}:{1}:{2}:{3}", day, uuid.UUID(int=1), Decimal("1.50"), _Color.RED) == (
        "2026-11-22:00000000-0000-0000-0000-000000000001:1.50:_Color.RED"
    )
    for value in (object(), {"size": 3}, {"red"}, _Filters(colors=set(), since=day)):
        with pytest.raises(TypeError, match=r"\{user:blake2b\}"):
            cache.format("search:{0}", value)


def test_the_default_key_takes_dates_and_ids(new_cache: NewCache) -> None:
    hook = RecordingHook()
    cache = new_cache(hooks=[hook])

    @cache(ttl=60)
    def report(day: dt.date, owner: uuid.UUID) -> str:
        return f"{owner.int}:{day.day}"

    assert report(dt.date(2026, 11, 22), uuid.UUID(int=1)) == "1:22"
    assert hook.events[0].key.endswith(
        ":day=datetime.date(2026, 11, 22):owner=UUID('00000000-0000-0000-0000-000000000001')"
    )


def test_a_field_inside_a_spec_is_refused(new_cache: NewCache) -> None:
    cache = new_cache()

    with pytest.raises(InvalidOptionsError, match="puts a field into the spec"):
        cache.format("nested:{0:{1}}", 7, ">3")


def test_a_template_that_mixes_numbered_and_bare_fields_is_refused_as_str_format_does(new_cache: NewCache) -> None:
    cache = new_cache()

    with pytest.raises(ValueError, match="numbering"):
        cache.format("{}:{0}", 1)


def test_a_value_with_no_canonical_form_names_its_type() -> None:
    class Point:
        pass

    with pytest.raises(TypeError, match="Point has no canonical form"):
        canonical_bytes(Point())


@dataclass
class _Team:
    name: str
    members: list[_Team] = field(default_factory=list["_Team"])


@pytest.mark.parametrize(
    ("template", "args", "kwargs"),
    [
        pytest.param("user:{}:{}", (1, "a"), {}, id="auto-numbered-fields"),
        pytest.param("pair:{1}:{0}", (1, 2), {}, id="numbered-fields-out-of-order"),
        pytest.param("user:{user_id!r}", (), {"user_id": "ada"}, id="named-field-with-a-conversion"),
        pytest.param("padded:{n:>4}", (), {"n": 7}, id="named-field-with-a-spec"),
        pytest.param("{{literal}}:{team.name}", (), {"team": _Team("core")}, id="escaped-braces-and-an-attribute"),
    ],
)
def test_a_template_fills_as_str_format_does(
    new_cache: NewCache, template: str, args: tuple[object, ...], kwargs: dict[str, object]
) -> None:
    cache = new_cache()

    filled = cache.format(template, *args, **kwargs)

    assert filled == template.format(*args, **kwargs)


@dataclass
class _Filters:
    colors: set[str]
    since: dt.date


def _keys(cache_outcomes: list[CallEvent]) -> list[str]:
    return [event.key for event in cache_outcomes]
