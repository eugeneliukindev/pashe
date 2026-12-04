# region imports and a partner

from redis import Redis

from pashe import Cache
from pashe.contrib.redis import RedisBackend

rates = {"EUR": 0.92, "GBP": 0.79}


def ask_partner(path):
    if not rates:
        raise ConnectionError("the partner is down")
    if path == "/token":
        return {"value": "secret", "expires_in": 3600}
    return rates.get(path.removeprefix("/rates/"))


# endregion

cache = Cache(RedisBackend(Redis.from_url("redis://localhost:6379")))  # every process of every machine


@cache(ttl=lambda token: token["expires_in"] - 60, key="payments:token")
def get_token() -> dict:
    return ask_partner("/token")
