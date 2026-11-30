from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend

cache = AsyncCache(AsyncMemoryBackend())

login_codes = cache.values("login_codes", str, ttl=600)


async def send_code(email: str) -> None:
    await login_codes.set(email, "482913")  # one process sends the mail


async def check_code(
    email: str,
    entered: str,
) -> bool:
    code = await login_codes.get(email)  # another process checks: None once it expired
    if code != entered:
        return False
    return await login_codes.delete(email)  # of two checks at once, one deletes it


async def main() -> None:
    await send_code("ada@example.com")
    assert await check_code("ada@example.com", "482913")
    assert not await check_code("ada@example.com", "482913")  # a code works once
