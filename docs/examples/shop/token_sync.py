from dataclasses import dataclass

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.contrib.msgspec import MsgspecJsonCodec

cache = Cache(MemoryBackend(), prefix="shop:", codec=MsgspecJsonCodec())


@dataclass
class Token:
    access_token: str
    expires_in: int  # seconds


def ask_for_token() -> Token:  # your payment provider
    return Token("a token", expires_in=3600)


@cache(ttl=lambda token: token.expires_in - 60, key="payments:token")
def get_token() -> Token:
    return ask_for_token()


def main() -> None:
    assert get_token() == Token("a token", expires_in=3600)
