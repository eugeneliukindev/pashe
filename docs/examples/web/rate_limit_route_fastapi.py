import tempfile
from pathlib import Path

from fastapi import Depends, FastAPI, Request

from pashe import AsyncRateLimiter
from pashe.backends import AsyncSQLiteBackend
from pashe.contrib.fastapi import rate_limit, rate_limited
from pashe.errors import RateLimitedError
from pashe.limits import FixedWindow

backend = AsyncSQLiteBackend(Path(tempfile.gettempdir()) / "my-app-cache.db")  # every process of the machine
limiter = AsyncRateLimiter(backend)
logins = FixedWindow(calls=5, per=60, ban_for=300)

app = FastAPI()
app.add_exception_handler(RateLimitedError, rate_limited)  # 429 with Retry-After


def client_key(request: Request) -> str:
    # behind a proxy, as uvicorn --forwarded-allow-ips sets it; never the first X-Forwarded-For, which the client writes
    return f"ip:{request.scope['client'][0]}"


@app.get("/catalog")
async def catalog() -> list[str]:
    return ["kettle"]


@app.get("/login", dependencies=[Depends(rate_limit(limiter, logins, key=client_key))])  # this route alone
async def login() -> str:
    return "ok"
