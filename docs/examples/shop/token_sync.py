from dataclasses import dataclass

from examples.shop.data_sync import payments
from examples.shop.shop_sync import cache


@dataclass
class Token:
    access_token: str
    expires_in: int  # seconds


@cache(ttl=lambda token: token.expires_in - 60, key="payments:token")
def get_token() -> Token:
    response = payments.post("/oauth/token", data={"grant_type": "client_credentials"})
    return Token(**response.json())


def main() -> None:
    get_token()
