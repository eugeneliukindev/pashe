"""What the GLIDE backend does past the contract every backend passes: when it connects."""

from __future__ import annotations

import urllib.parse
from typing import TYPE_CHECKING

import pytest

from pashe.errors import BackendError
from tests.harness.helpers import call, close

if TYPE_CHECKING:
    from tests.harness.helpers import EitherBackend, Side

glide = pytest.importorskip("glide", reason="GLIDE has no build for Python 3.15 nor for one without the GIL")


def _backend(side: Side, host: str, port: int) -> EitherBackend:
    from pashe.contrib.glide import AsyncGlideBackend, GlideBackend  # noqa: PLC0415 - after the skip above

    configuration = glide.GlideClientConfiguration([glide.NodeAddress(host, port)], request_timeout=1000)
    backend: EitherBackend = AsyncGlideBackend(configuration) if side.is_async else GlideBackend(configuration)
    return backend


@pytest.mark.redis
async def test_open_connects_before_the_first_command(side: Side, redis_url: str, key_prefix: str) -> None:
    url = urllib.parse.urlsplit(redis_url)
    assert url.hostname is not None
    assert url.port is not None
    backend = _backend(side, url.hostname, url.port)

    await call(backend.open)
    await call(backend.set, f"{key_prefix}a", b"1")

    assert await call(backend.get, f"{key_prefix}a") == b"1"
    await close(backend)


async def test_open_raises_while_the_server_is_unreachable(side: Side) -> None:
    backend = _backend(side, "127.0.0.1", 1)  # no server listens on port 1

    with pytest.raises(BackendError):
        await call(backend.open)

    await close(backend)
