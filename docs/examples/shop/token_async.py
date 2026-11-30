from dataclasses import dataclass

from examples.shop.data_async import payments, start
from examples.shop.shop_async import cache


@dataclass
class Token:
    access_token: str
    expires_in: int  # seconds


@cache(ttl=lambda token: token.expires_in - 60, key="payments:token")
async def get_token() -> Token:
    response = await payments.post("/oauth/token", data={"grant_type": "client_credentials"})
    return Token(**response.json())


async def main() -> None:
    await start()  # opens the database of the shop
    await get_token()
