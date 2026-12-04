import tempfile
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any

from litestar import Litestar, get
from litestar.middleware import DefineMiddleware

from pashe import AsyncRateLimiter
from pashe.asgi import RateLimitMiddleware
from pashe.backends import AsyncSQLiteBackend
from pashe.limits import FixedWindow

backend = AsyncSQLiteBackend(Path(tempfile.gettempdir()) / "my-app-cache.db")  # every process of the machine
limiter = AsyncRateLimiter(backend)
limit = FixedWindow(calls=5, per=60, ban_for=300)


def client(scope: MutableMapping[str, Any]) -> str:
    # behind a proxy, as uvicorn --forwarded-allow-ips sets it; never the first X-Forwarded-For, which the client writes
    return f"ip:{scope['client'][0]}"


logins = DefineMiddleware(RateLimitMiddleware, limiter=limiter, limit=limit, key=client)  # type: ignore[arg-type]  # Litestar types ASGI with TypedDicts, Starlette and pashe with mappings


@get("/catalog")
async def catalog() -> list[str]:
    return ["kettle"]


@get("/login", middleware=[logins])  # this route alone
async def login() -> str:
    return "ok"


app = Litestar(route_handlers=[catalog, login])
