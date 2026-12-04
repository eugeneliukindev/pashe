"""Cached functions of a Cache alone: the functions and the types of options it refuses."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from pashe.backends import AsyncMemoryBackend
from pashe.errors import InvalidOptionsError
from pashe.options import Fallback, IfError, NotFound

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.harness.helpers import NewAsyncCache, NewCache


# Options


def test_a_lambda_without_a_key_is_refused_at_the_decorator(new_cache: NewCache) -> None:
    cache = new_cache()

    with pytest.raises(InvalidOptionsError, match="lambda"):
        cache(ttl=60)(lambda user_id: user_id)


@pytest.mark.parametrize(
    ("make", "message"),
    [
        pytest.param(
            lambda new_cache: new_cache()(ttl=_as_untyped("60")),
            "ttl must be int or float or timedelta or a function, not str",
            id="ttl-as-text",
        ),
        pytest.param(
            lambda new_cache: new_cache()(ttl=60, tags=_as_untyped("users")),
            "tags must be list or tuple, not str",
            id="tags-as-one-text",
        ),
        pytest.param(
            lambda new_cache: new_cache()(ttl=60, tags=_as_untyped(["users", 1])),
            r"tags\[1\] must be str, not int",
            id="a-tag-not-text",
        ),
        pytest.param(
            lambda _: IfError(_as_untyped("60")),
            "IfError.stale_for must be int or float or timedelta, not str",
            id="if-error-stale-for-as-text",
        ),
        pytest.param(
            lambda _: IfError(60, on=_as_untyped([ValueError])),
            "IfError.on must be a class of exceptions, such as ValueError, or a tuple of them",
            id="if-error-on-a-list",
        ),
        pytest.param(
            lambda _: NotFound(30, on=_as_untyped((ValueError, 1))),
            "NotFound.on must be a class of exceptions, such as ValueError, or a tuple of them, not 1",
            id="not-found-on-a-tuple-with-a-number",
        ),
        pytest.param(
            lambda _: NotFound(30, on=_as_untyped([ValueError])),
            "NotFound.on must be a class of exceptions, such as ValueError, or a tuple of them",
            id="not-found-on-a-list",
        ),
        pytest.param(
            lambda new_cache: new_cache(fallback=_as_untyped(Fallback(AsyncMemoryBackend()))),
            "Fallback.backend must be Backend, not AsyncMemoryBackend",
            id="fallback-of-the-other-side",
        ),
    ],
)
def test_options_are_checked_against_their_types(
    new_cache: NewCache,
    make: Callable[[NewCache], object],
    message: str,
) -> None:
    with pytest.raises(TypeError, match=message):
        make(new_cache)


def test_a_function_of_the_other_side_is_refused(new_cache: NewCache, new_async_cache: NewAsyncCache) -> None:
    def get_user(user_id: int) -> int:
        return user_id

    async def aget_user(user_id: int) -> int:
        return user_id

    with pytest.raises(TypeError, match="AsyncCache"):
        new_cache()(ttl=60)(aget_user)
    with pytest.raises(TypeError, match="Cache"):
        new_async_cache()(ttl=60)(get_user)  # type: ignore[arg-type]


def _as_untyped(value: object) -> Any:
    return value
