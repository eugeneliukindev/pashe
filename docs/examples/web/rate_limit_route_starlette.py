import tempfile
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route

from pashe import AsyncRateLimiter
from pashe.asgi import RateLimitMiddleware
from pashe.backends import AsyncSQLiteBackend
from pashe.limits import FixedWindow

backend = AsyncSQLiteBackend(Path(tempfile.gettempdir()) / "my-app-cache.db")  # every process of the machine
limiter = AsyncRateLimiter(backend)
logins = FixedWindow(calls=5, per=60, ban_for=300)


def client(scope: MutableMapping[str, Any]) -> str:
    # behind a proxy, as uvicorn --forwarded-allow-ips sets it; never the first X-Forwarded-For, which the client writes
    return f"ip:{scope['client'][0]}"


async def catalog(request: Request) -> JSONResponse:
    return JSONResponse(["kettle"])


async def login(request: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


app = Starlette(
    routes=[
        Route("/catalog", catalog),
        Route("/login", login, middleware=[Middleware(RateLimitMiddleware, limiter=limiter, limit=logins, key=client)]),
    ],
)
