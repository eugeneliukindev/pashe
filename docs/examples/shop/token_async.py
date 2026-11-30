from dataclasses import dataclass

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.contrib.msgspec import MsgspecJsonCodec

cache = AsyncCache(AsyncMemoryBackend(), prefix="shop:", codec=MsgspecJsonCodec())


@dataclass
class Token:
    access_token: str
    expires_in: int  # seconds


async def ask_for_token() -> Token:  # your payment provider
    return Token("a token", expires_in=3600)


@cache(ttl=lambda token: token.expires_in - 60, key="payments:token")
async def get_token() -> Token:
    return await ask_for_token()


async def main() -> None:
    assert await get_token() == Token("a token", expires_in=3600)
