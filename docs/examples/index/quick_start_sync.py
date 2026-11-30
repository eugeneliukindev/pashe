import os
from typing import TypedDict

from redis import Redis

from pashe import Cache
from pashe.contrib.redis import RedisBackend
from pashe.options import Stale

cache = Cache(RedisBackend(Redis.from_url(os.environ["REDIS_URL"])), prefix="users:")


class User(TypedDict):
    id: int


def load_user_from_the_database(user_id: int) -> User:
    return User(id=user_id)  # your query to the database


@cache(ttl=300, tags=["users"], stale=Stale(while_revalidate=30))
def get_user(user_id: int) -> User:
    return load_user_from_the_database(user_id)


def main() -> None:
    get_user(1)  # loads and stores
    get_user(1)  # answered from Redis
    cache.invalidate_tags("users")  # every entry tagged "users" is a miss now
    assert get_user(1) == User(id=1)
