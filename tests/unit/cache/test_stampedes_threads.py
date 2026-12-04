"""Stampedes and the limits of a load of a Cache alone: threads share a load, no timeout stops one."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

import pytest

from pashe.errors import InvalidOptionsError
from pashe.options import IfSlow, Load, Stale, Stampede

if TYPE_CHECKING:
    from tests.harness.helpers import Clock, NewCache


# A hard limit of a load


def test_a_sync_cache_refuses_a_timeout_of_its_loads(new_cache: NewCache) -> None:
    cache = new_cache()

    with pytest.raises(InvalidOptionsError, match="cannot be stopped in its thread"):
        cache(ttl=60, load=Load(timeout=1))


def test_share_loads_shares_one_load_between_threads(new_cache: NewCache) -> None:
    cache = new_cache()
    started = 0
    release = threading.Event()

    @cache(ttl=60, stampede=Stampede(share_loads=True))
    def get_user(user_id: int) -> int:
        nonlocal started
        started += 1
        release.wait(1)
        return user_id

    users: list[int] = []
    threads = [threading.Thread(target=lambda: users.append(get_user(1))) for _ in range(5)]

    for thread in threads:
        thread.start()
    time.sleep(0.05)
    release.set()
    for thread in threads:
        thread.join()

    assert users == [1] * 5
    assert started == 1


def test_threads_that_share_a_failing_load_each_get_its_error(new_cache: NewCache) -> None:
    cache = new_cache()
    started = 0
    release = threading.Event()

    @cache(ttl=60)
    def get_user(user_id: int) -> int:
        nonlocal started
        started += 1
        release.wait(1)
        msg = f"user {user_id} is gone"
        raise LookupError(msg)

    errors: list[BaseException] = []

    def fetch() -> None:
        try:
            get_user(1)
        except LookupError as error:
            errors.append(error)

    threads = [threading.Thread(target=fetch) for _ in range(5)]
    for thread in threads:
        thread.start()
    time.sleep(0.05)
    release.set()
    for thread in threads:
        thread.join()

    assert [str(error) for error in errors] == ["user 1 is gone"] * 5
    assert started == 1


@pytest.mark.parametrize(
    "stale",
    [
        pytest.param(Stale(if_error=60), id="stale-if-error"),
        pytest.param(Stale(if_slow=IfSlow(60, after=30)), id="stale-if-slow"),
    ],
)
def test_a_stale_result_answers_at_once_while_every_place_is_taken(
    new_cache: NewCache, clock: Clock, stale: Stale
) -> None:
    cache = new_cache(clock=clock)
    started, release = threading.Event(), threading.Event()
    loads: list[int] = []

    @cache(ttl=10, stale=stale, load=Load(max_at_once=1))
    def get_report(report_id: int) -> int:
        loads.append(report_id)
        if report_id == 2:
            started.set()
            release.wait(timeout=5)
        return report_id

    get_report(1)
    clock.now += 11
    holder = threading.Thread(target=get_report, args=(2,))
    holder.start()
    started.wait(timeout=5)

    answer = get_report(1)
    held = holder.is_alive()
    release.set()
    holder.join()
    cache.close()

    assert (answer, held, loads) == (1, True, [1, 2])
