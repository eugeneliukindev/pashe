# region imports and a partner

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

rates = {"EUR": 0.92, "GBP": 0.79}


async def ask_partner(path):
    if not rates:
        raise ConnectionError("the partner is down")
    if path == "/token":
        return {"value": "secret", "expires_in": 3600}
    return rates.get(path.removeprefix("/rates/"))


# endregion

cache = AsyncCache(AsyncMemoryBackend())  # this process alone


@cache(ttl=lambda token: token["expires_in"] - 60, key="token")
async def get_token() -> dict:
    return await ask_partner("/token")
