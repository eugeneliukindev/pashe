"""A cached function of a Cache alone over a backend that refuses writes: the fallback keeps what it could not."""

from __future__ import annotations

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.hooks import CacheStatus
from pashe.options import Fallback
from tests.harness.helpers import RecordingHook, Source, WritesFail


def test_the_fallback_answers_a_tagged_result_whose_write_failed() -> None:
    hook = RecordingHook()
    backend = WritesFail()
    cache = Cache(backend, hooks=[hook], fallback=Fallback(MemoryBackend()))
    source = Source()

    @cache(ttl=60, tags=["users"])
    def get_user(user_id: int) -> dict[str, int]:
        return source(user_id)

    get_user(1)
    get_user.delete(1)
    backend.writes_broken = True

    get_user(1)
    backend.down = True
    user = get_user(1)

    assert user == {"id": 1, "version": 1}
    assert source.calls == 2
    assert hook.statuses[-1] is CacheStatus.FALLBACK
