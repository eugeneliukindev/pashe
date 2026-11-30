from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())


@cache.slot(ttl=600, key="otp:{email}")
async def login_code(email: str) -> str:
    raise NotImplementedError  # never runs: the signature finds the value, the annotation types it


async def send_code(email: str) -> None:
    await login_code.set("482913", email)  # one process sends the mail


async def check_code(
    email: str,
    entered: str,
) -> bool:
    code = await login_code.get(email)  # another process checks: None once it expired
    if code != entered:
        return False
    await login_code.delete(email)  # a one-time code
    return True


async def main() -> None:
    await send_code("ada@example.com")
    assert await check_code("ada@example.com", "482913")
    assert not await check_code("ada@example.com", "482913")  # a code works once
