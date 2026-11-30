import contextlib
from datetime import timedelta

import httpx

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.errors import NotFoundError
from pashe.options import Negative, Stale

cache = AsyncCache(AsyncMemoryBackend(), prefix="shop:")


def answer(request: httpx.Request) -> httpx.Response:  # the partner; leave transport= out for yours
    rates = {"/rates/EUR": 0.92}
    if request.url.path not in rates:
        return httpx.Response(404)
    return httpx.Response(200, json={"rate": rates[request.url.path]})


partner = httpx.AsyncClient(base_url="https://partner.example", transport=httpx.MockTransport(answer))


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
    assert await get_rate("EUR") == 0.92
    with contextlib.suppress(NotFoundError):  # the cache remembers it for 10 minutes
        await get_rate("XXX")
