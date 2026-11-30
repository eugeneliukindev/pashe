# region imports and a partner

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import IfError, Stale

rates = {"EUR": 0.92, "GBP": 0.79}


async def ask_partner(path):
    if not rates:
        raise ConnectionError("the partner is down")
    if path == "/token":
        return {"value": "secret", "expires_in": 3600}
    return rates.get(path.removeprefix("/rates/"))


# endregion

cache = AsyncCache(AsyncMemoryBackend())  # this process alone


@cache.batch(ttl=60, key="rate:{}", stale=Stale(if_error=IfError(stale_for=600, on=ConnectionError)))
async def get_rates(currencies: list[str]) -> dict[str, float]:
    return {currency: await ask_partner(f"/rates/{currency}") for currency in currencies}


def take_partner_down() -> None:
    rates.clear()
