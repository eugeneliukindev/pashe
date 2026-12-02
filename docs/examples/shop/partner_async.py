# region imports and a partner

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.options import IfError, NotFound, Stale

rates = {"EUR": 0.92, "GBP": 0.79}


async def ask_partner(path):
    if not rates:
        raise ConnectionError("the partner is down")
    if path == "/token":
        return {"value": "secret", "expires_in": 3600}
    return rates.get(path.removeprefix("/rates/"))


# endregion

cache = AsyncCache(AsyncMemoryBackend())  # this process alone


class UnknownCurrencyError(LookupError):
    pass


@cache(
    ttl=600,
    key="rate:{currency}",
    stale=Stale(if_error=IfError(stale_for=3600, on=ConnectionError)),
    not_found=NotFound(ttl=600, on=UnknownCurrencyError),
)
async def get_rate(currency: str) -> float:
    answer = await ask_partner(f"/rates/{currency}")
    if answer is None:
        raise UnknownCurrencyError(currency)
    return answer


def take_partner_down() -> None:
    rates.clear()
