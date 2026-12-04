"""The cache of Django over a pashe Cache, and tags invalidated after a commit of Django."""

from __future__ import annotations

import contextlib
import functools
from decimal import Decimal
from typing import TYPE_CHECKING

import django
import pytest
from django.conf import settings

if not settings.configured:
    settings.configure(
        INSTALLED_APPS=["tests.integration.frameworks.django_app"],
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        CACHES={},
    )
    django.setup()

from django.db import connection, transaction

from pashe import AsyncCache, Cache
from pashe.backends import AsyncMemoryBackend, MemoryBackend
from pashe.codecs import PickleCodec
from pashe.contrib.django import PasheCache
from pashe.errors import InvalidOptionsError
from pashe.hooks import CacheStatus, StatsHook
from pashe.options import Fallback
from tests.harness.helpers import FailingMemoryBackend
from tests.integration.frameworks.django_app.models import Product

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from pashe import CachedFunction
    from tests.harness.helpers import Clock

DJANGO_CACHE = Cache(MemoryBackend(), codec=PickleCodec(secret="a secret of sixteen bytes or more"))


# The cache of Django


def test_a_value_set_is_got_until_its_timeout(clock: Clock) -> None:
    cache = _django_cache(clock)
    cache.set("greeting", "hello", timeout=30)

    fresh = cache.get("greeting")
    clock.now += 31

    assert (fresh, cache.get("greeting", "gone")) == ("hello", "gone")


def test_a_cached_none_is_not_a_miss(clock: Clock) -> None:
    cache = _django_cache(clock)

    cache.set("nothing", None)

    assert cache.get("nothing", "missing") is None
    assert cache.get_or_set("nothing", "loaded") is None


@pytest.mark.parametrize(
    ("timeout", "kept"),
    [
        pytest.param(0, False, id="zero-expires-at-once"),
        pytest.param(-1, False, id="negative-expires-at-once"),
        pytest.param(None, True, id="none-keeps-it"),
    ],
)
def test_a_timeout_of_zero_expires_at_once_and_none_keeps_it(
    clock: Clock,
    timeout: float | None,
    kept: bool,  # noqa: FBT001 - a parameter of the test
) -> None:
    cache = _django_cache(clock)

    cache.set("key", "value", timeout=timeout)
    clock.now += 86_400

    assert ("key" in cache) is kept


def test_add_stores_only_a_key_that_holds_no_value(clock: Clock) -> None:
    cache = _django_cache(clock)

    first = cache.add("job", "first", timeout=60)
    taken = cache.add("job", "second")
    clock.now += 61
    after_expiry = cache.add("job", "third")

    assert (first, taken, after_expiry) == (True, False, True)
    assert cache.get("job") == "third"


def test_add_takes_the_key_of_a_cleared_value(clock: Clock) -> None:
    cache = _django_cache(clock)
    cache.add("job", "first")

    cache.clear()
    added = cache.add("job", "second")

    assert added
    assert cache.get("job") == "second"


def test_of_two_processes_that_add_one_key_one_stores() -> None:
    backend = MemoryBackend()
    first, second = (PasheCache("", {"OPTIONS": {"CACHE": Cache(backend)}}) for _ in range(2))

    added = [first.add("job", "first"), second.add("job", "second")]

    assert added == [True, False]


def test_the_version_and_the_prefix_of_django_make_other_keys(clock: Clock) -> None:
    cache = _django_cache(clock, KEY_PREFIX="shop")
    cache.set("rates", 1, version=1)

    assert (cache.get("rates", version=1), cache.get("rates", version=2)) == (1, None)


def test_many_values_touch_and_clear(clock: Clock) -> None:
    cache = _django_cache(clock)
    cache.set_many({"a": 1, "b": 2}, timeout=10)

    found = cache.get_many(["a", "b", "c"])
    touched = [cache.touch("a", timeout=100), cache.touch("missing")]
    clock.now += 50
    kept = cache.get_many(["a", "b"])
    cache.clear()

    assert (found, touched, kept) == ({"a": 1, "b": 2}, [True, False], {"a": 1})
    assert cache.get_many(["a", "b"]) == {}


def test_delete_many_and_a_set_many_of_no_time_drop_their_keys(clock: Clock) -> None:
    cache = _django_cache(clock)
    cache.set_many({"a": 1, "b": 2, "c": 3, "d": 4}, timeout=10)

    cache.delete_many(["a", "b", "missing"])
    cache.set_many({"c": 5}, timeout=0)

    assert cache.get_many(["a", "b", "c", "d"]) == {"d": 4}


def test_the_hooks_of_the_pashe_cache_count_the_calls_of_django() -> None:
    stats = StatsHook()
    cache = PasheCache("", {"OPTIONS": {"CACHE": Cache(MemoryBackend(), hooks=[stats]), "VALUES_NAME": "sessions"}})
    cache.set("abc", "ada")

    cache.get("abc")
    cache.get("gone")

    assert stats.stats()["sessions"].statuses == {CacheStatus.HIT: 1, CacheStatus.MISS: 1}


def test_the_fallback_of_the_pashe_cache_answers_django_while_the_backend_fails() -> None:
    backend = FailingMemoryBackend()
    cache = PasheCache("", {"OPTIONS": {"CACHE": Cache(backend, fallback=Fallback(MemoryBackend()))}})
    backend.down = True

    cache.set("session", "ada")

    assert cache.get("session") == "ada"


def test_the_cache_goes_by_its_dotted_path() -> None:
    cache = PasheCache("", {"OPTIONS": {"CACHE": "tests.integration.frameworks.test_django.DJANGO_CACHE"}})

    cache.set("rates", Decimal("1.08"))

    assert cache.get("rates") == Decimal("1.08")


@pytest.mark.parametrize(
    ("options", "message"),
    [
        pytest.param({}, 'need "CACHE"', id="no-cache"),
        pytest.param(
            {"CACHE": AsyncCache(AsyncMemoryBackend())},
            "the cache of Django is sync",
            id="an-async-cache",
        ),
    ],
)
def test_options_without_a_sync_cache_are_refused(options: dict[str, object], message: str) -> None:
    with pytest.raises(InvalidOptionsError, match=message):
        PasheCache("", {"OPTIONS": options})


# Tags invalidated after a commit


def test_a_write_invalidates_its_tags_once_its_transaction_commits() -> None:
    cache = Cache(MemoryBackend())
    get_name, loads = _cached_names(cache)
    rename = _rename(cache)
    product = Product.objects.create(name="Kettle")
    get_name(product.pk)

    with transaction.atomic():
        rename(product.pk, "Teapot")
        inside = get_name(product.pk)
    after = get_name(product.pk)

    assert (inside, after) == ("Kettle", "Teapot")
    assert len(loads) == 2


def test_a_rolled_back_savepoint_invalidates_nothing() -> None:
    cache = Cache(MemoryBackend())
    get_name, loads = _cached_names(cache)
    rename = _rename(cache)
    product = Product.objects.create(name="Kettle")
    get_name(product.pk)

    with transaction.atomic(), contextlib.suppress(RuntimeError), transaction.atomic():
        rename(product.pk, "Teapot")
        raise RuntimeError
    get_name(product.pk)

    assert len(loads) == 1


@pytest.fixture(scope="module", autouse=True)
def _products_table() -> Iterator[None]:
    with connection.schema_editor() as editor:
        editor.create_model(Product)

    yield

    with connection.schema_editor() as editor:
        editor.delete_model(Product)


def _django_cache(clock: Clock, **params: object) -> PasheCache:
    pashe_cache = Cache(MemoryBackend(clock=clock), clock=clock)
    return PasheCache("", {"OPTIONS": {"CACHE": pashe_cache}, **params})


def _cached_names(cache: Cache) -> tuple[CachedFunction[[int], str], list[int]]:
    loads: list[int] = []

    @cache(ttl=60, key="product:{product_id}", tags=["product:{product_id}"])
    def get_name(product_id: int) -> str:
        loads.append(product_id)
        return str(Product.objects.get(pk=product_id))

    return get_name, loads


def _rename(cache: Cache) -> Callable[[int, str], None]:
    def rename(product_id: int, name: str) -> None:
        Product.objects.filter(pk=product_id).update(name=name)
        transaction.on_commit(functools.partial(cache.invalidate_tags, f"product:{product_id}"), robust=True)

    return rename
