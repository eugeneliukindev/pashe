# --8<-- [start:show]
import tempfile
from datetime import timedelta
from pathlib import Path
from typing import TypedDict

from pashe import AsyncCache
from pashe.backends import AsyncSQLiteBackend
from pashe.options import Load, Negative, Stale, Stampede, Store

cache = AsyncCache(
    AsyncSQLiteBackend(Path(tempfile.gettempdir()) / "my-app-cache.db")
)  # lock_for takes a shared backend


class User(TypedDict):
    id: int
    active: bool


class UserNotFoundError(Exception): ...


def worth_keeping(user: User) -> bool:
    return user["active"]


stale = Stale(
    while_revalidate=30,  # answer at once, reload behind
    if_error=timedelta(minutes=10),  # answer the errors of if_error_on
    if_error_on=(ConnectionError,),  # the errors it answers; every Exception by default
    if_slow=60,  # answer a load slower than slow_after
    slow_after=0.5,  # how long a call waits for the load
    revalidate_for=120,  # the longest a reload behind runs
)
stampede = Stampede(
    share_loads=True,  # one load per key in this process
    lock_for=5,  # one load in every process
    revalidate_early=10,  # reload before the ttl ends; or XFetch()
    jitter=0.1,  # spread every ttl by +-10%
)
load = Load(
    max_at_once=10,  # loads at once in this process
    timeout=5,  # cancel a load past it, the wait counted
)
store = Store(
    when=worth_keeping,  # store only what it is true of
    slower_than=0,  # store only loads this slow
    max_bytes=None,  # store only payloads this small
)
negative = Negative(
    on=(UserNotFoundError,),  # errors that mean not found
    ttl=30,  # how long one is kept
)


@cache(
    ttl=60,  # fresh this long, or a function of the result
    key="user:{user_id}",  # a template; None: name and arguments
    tags=["users", "user:{user_id}"],  # what invalidate_tags drops it by
    stale=stale,  # when an old result answers
    stampede=stampede,  # how the loads of a key are shared
    load=load,  # how much a load may cost the source
    store=store,  # which results are stored
    negative=negative,  # which errors are kept as answers
)
async def get_user(user_id: int) -> User:
    return User(id=user_id, active=True)  # your query to the database


async def main() -> None:
    await get_user(1)


# --8<-- [end:show]
