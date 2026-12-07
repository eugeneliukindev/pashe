"""What the GLIDE backend does past the contract every backend passes: when it connects."""

from __future__ import annotations

import urllib.parse
from typing import TYPE_CHECKING

import pytest

from pashe.errors import BackendError

if TYPE_CHECKING:
    from pashe.backends import AsyncBackend

glide = pytest.importorskip("glide", reason="GLIDE has no build for Python 3.15 nor for one without the GIL")

from pashe.contrib.glide import AsyncGlideBackend  # noqa: E402 - after the skip above


@pytest.mark.redis
async def test_open_connects_before_the_first_command(redis_url: str, key_prefix: str) -> None:
    url = urllib.parse.urlsplit(redis_url)
    assert url.hostname is not None
    assert url.port is not None
    backend = _backend(url.hostname, url.port)

    await backend.open()
    await backend.set(f"{key_prefix}a", b"1")

    assert await backend.get(f"{key_prefix}a") == b"1"
    await backend.close()


async def test_open_raises_while_the_server_is_unreachable() -> None:
    backend = _backend("127.0.0.1", 1)  # no server listens on port 1

    with pytest.raises(BackendError):
        await backend.open()

    await backend.close()


def _backend(host: str, port: int) -> AsyncBackend:
    configuration = glide.GlideClientConfiguration([glide.NodeAddress(host, port)], request_timeout=1000)
    backend: AsyncBackend = AsyncGlideBackend(configuration)  # an Any where GLIDE is not installed
    return backend
