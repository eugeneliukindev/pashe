"""Django: its cache over a pashe Cache; the django extra.

The pashe cache is built in code, and the settings of Django name it::

    # shop/caching.py
    cache = Cache(backend, prefix="shop:", hooks=[headers])  # the cached functions
    django_cache = Cache(backend, prefix="django:", codec=PickleCodec(secret=secret))  # Django keeps any object

    # settings.py
    CACHES = {
        "default": {"BACKEND": "pashe.contrib.django.PasheCache", "OPTIONS": {"CACHE": "shop.caching.django_cache"}}
    }
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final, final, override

from pashe import Cache
from pashe.errors import InvalidOptionsError, MissingExtraError

try:  # noqa: WPS229 - the imports of one extra fail together
    from django.core.cache.backends.base import DEFAULT_TIMEOUT, BaseCache
    from django.utils.module_loading import import_string
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "django", name=error.name) from error

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from pashe import Entries

__all__ = ["PasheCache"]

_FOREVER_SECONDS: Final = 31_536_000  # 365 days for a timeout of None, "never expires": an entry of pashe has a TTL
_DEFAULT_NAME: Final = "django"


@final
class PasheCache(BaseCache):
    """The cache of Django over a pashe Cache: its hooks, its fallback and its backend serve Django too.

    Sessions, ``cache_page``, template fragments and ``django.core.cache.cache`` keep their values
    as entries of the pashe cache, by the keys of Django: KEY_PREFIX, VERSION and KEY_FUNCTION work
    as Django says. The hooks count their calls; while the backend fails, a fallback of the cache
    answers and keeps them.

    OPTIONS take ``CACHE``, a pashe Cache or its dotted path, and ``NAME``, what the hooks name the
    values by and what ``clear()`` makes misses, ``"django"`` by default. Give Django a cache of its
    own: one with CacheHeadersHook would make a page that reads a session cacheable, and Django
    keeps objects that only a PickleCodec takes. A timeout of None keeps a value for a year.
    ``close()``, which Django calls after every request, leaves the pashe cache open.

    Examples:
        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.contrib.django import PasheCache
        >>> django_cache = PasheCache("", {"OPTIONS": {"CACHE": Cache(MemoryBackend())}})
        >>> django_cache.set("greeting", "hello", timeout=30)
        >>> django_cache.get("greeting")
        'hello'
        >>> django_cache.add("greeting", "hi")
        False
    """

    def __init__(self, location: str, params: dict[str, Any]) -> None:  # noqa: ARG002, WPS110 - Django passes both, by these names
        """Made by Django from an entry of CACHES.

        Args:
            location: the LOCATION of the entry, unused: the pashe cache knows its backend.
            params: the rest of the entry: TIMEOUT, KEY_PREFIX, VERSION, KEY_FUNCTION and OPTIONS.

        Raises:
            InvalidOptionsError: OPTIONS names no CACHE, or one that is no Cache: Django's cache is
                sync, so an AsyncCache is refused.
        """
        super().__init__(params)
        options = params.get("OPTIONS", {})
        cache = options.get("CACHE")
        if cache is None:
            msg = 'OPTIONS of a PasheCache need "CACHE": a pashe Cache or its dotted path, such as "shop.caching.cache"'
            raise InvalidOptionsError(msg)
        cache = import_string(cache) if isinstance(cache, str) else cache
        if not isinstance(cache, Cache):
            msg = f"OPTIONS CACHE of a PasheCache is {cache!r}: a Cache, as the cache of Django is sync"
            raise InvalidOptionsError(msg)

        # each value goes as [value], so a cached None is told apart from a miss; every call gives its ttl
        self._entries: Entries[list[object]] = cache.entries(
            options.get("NAME", _DEFAULT_NAME), list, ttl=_FOREVER_SECONDS
        )

    @override
    def add(
        self,
        key: str,
        value: object,
        timeout: float | None = DEFAULT_TIMEOUT,
        version: int | None = None,
    ) -> bool:
        key = self.make_and_validate_key(key, version=version)
        seconds = self._seconds(timeout)
        if seconds is None:  # Django's timeout of 0: would it have been added?
            return self._entries.get(key) is None
        return self._entries.add(key, [value], ttl=seconds)

    @override
    def get(self, key: str, default: object = None, version: int | None = None) -> Any:
        found = self._entries.get(self.make_and_validate_key(key, version=version))
        return default if found is None else found[0]

    @override
    def set(
        self,
        key: str,
        value: object,
        timeout: float | None = DEFAULT_TIMEOUT,
        version: int | None = None,
    ) -> None:
        key = self.make_and_validate_key(key, version=version)
        seconds = self._seconds(timeout)
        if seconds is None:
            self._entries.delete(key)
            return
        self._entries.set(key, [value], ttl=seconds)

    @override
    def touch(
        self,
        key: str,
        timeout: float | None = DEFAULT_TIMEOUT,
        version: int | None = None,
    ) -> bool:
        key = self.make_and_validate_key(key, version=version)
        seconds = self._seconds(timeout)
        if seconds is None:
            return self._entries.delete(key)
        return self._entries.touch(key, ttl=seconds)

    @override
    def delete(self, key: str, version: int | None = None) -> bool:
        return self._entries.delete(self.make_and_validate_key(key, version=version))

    @override
    def get_many(self, keys: Iterable[str], version: int | None = None) -> dict[str, Any]:
        by_made_key = {self.make_and_validate_key(key, version=version): key for key in keys}
        found = self._entries.get_many(list(by_made_key))
        return {by_made_key[made_key]: values[0] for made_key, values in found.items()}

    @override
    def set_many(
        self,
        data: Mapping[str, object],
        timeout: float | None = DEFAULT_TIMEOUT,
        version: int | None = None,
    ) -> list[str]:
        values = {self.make_and_validate_key(key, version=version): [value] for key, value in data.items()}
        seconds = self._seconds(timeout)
        if seconds is None:
            for expired in values:
                self._entries.delete(expired)
        else:
            self._entries.set_many(values, ttl=seconds)
        return []  # every key is written, or the backend raised

    @override
    def clear(self) -> None:
        self._entries.invalidate_all()

    def _seconds(self, timeout: object) -> float | None:
        """Seconds a value is fresh, as Django gives a timeout; None when it expires at once."""
        if timeout is DEFAULT_TIMEOUT:
            timeout = self.default_timeout
        if timeout is None:
            return _FOREVER_SECONDS
        seconds = float(timeout)  # type: ignore[arg-type]  # Django passes a number or None
        return seconds if seconds > 0 else None
