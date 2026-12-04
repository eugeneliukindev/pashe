# region imports and a partner

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import Stale

rates = {"EUR": 0.92, "GBP": 0.79}


async def ask_partner(path):
    if not rates:
        raise ConnectionError("the partner is down")
    if path == "/token":
        return {"value": "secret", "expires_in": 3600}
    return rates.get(path.removeprefix("/rates/"))


# endregion

cache = AsyncCache(AsyncMemoryBackend())  # this process alone


@cache.batch(ttl=60, key="rate:{}", stale=Stale(while_revalidate=30))
async def get_rates(currencies: list[str]) -> dict[str, float]:
    return {currency: await ask_partner(f"/rates/{currency}") for currency in currencies}


def change_the_rates() -> None:
    rates.update(EUR=0.93, GBP=0.8)
