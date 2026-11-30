from datetime import timedelta

import httpx

from pashe.options import Negative, Stale

from examples.shop.data_async import partner, start
from examples.shop.shop_async import cache


class UnknownCurrencyError(LookupError):
    pass


@cache(
    ttl=600,
    stale=Stale(if_error=timedelta(hours=1), if_error_on=(httpx.HTTPError,)),
    negative=Negative(on=(UnknownCurrencyError,), ttl=timedelta(minutes=10)),
)
async def get_rate(currency: str) -> float:
    response = await partner.get(f"/rates/{currency}")
    if response.status_code == httpx.codes.NOT_FOUND:
        raise UnknownCurrencyError(currency)
    response.raise_for_status()
    return float(response.json()["rate"])


async def main() -> None:
    await start()  # opens the database of the shop
    assert await get_rate("EUR") == 0.92
