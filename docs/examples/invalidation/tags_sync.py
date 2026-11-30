import os

from redis import Redis

from pashe import Cache
from pashe.contrib.redis import RedisBackend

cache = Cache(RedisBackend(Redis.from_url(os.environ["REDIS_URL"])))


@cache(ttl=600, tags=["users", "user:{user_id}", "team:{team_id}"])
def get_member(user_id: int, team_id: int) -> dict[str, int]:
    return {"user": user_id, "team": team_id}


def main() -> None:
    get_member(1, team_id=7)
    get_member(2, team_id=7)

    cache.invalidate_tags("user:1")  # get_member(1, ...) refreshes, get_member(2, ...) does not
    cache.invalidate_tags("team:7")  # both refresh
    cache.invalidate_tags("users")  # every result of every member refreshes
    assert get_member.get(1, team_id=7) is None
