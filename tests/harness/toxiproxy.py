"""Toxiproxy between a test and a server: a network that lags, cuts or drips the answers, as a real one does."""

from __future__ import annotations

import contextlib
import socket
import time
import uuid
from typing import TYPE_CHECKING, final

import httpx
from testcontainers.core.container import DockerContainer

if TYPE_CHECKING:
    from collections.abc import Generator

_IMAGE = "ghcr.io/shopify/toxiproxy:2.12.0"


@final
class Proxy:
    """One proxy: a test connects to its address instead of the server's, and adds toxics to what flows."""

    __slots__ = ("_api", "_name", "address")

    def __init__(self, api: httpx.Client, name: str, address: tuple[str, int]) -> None:
        self._api = api
        self._name = name
        self.address = address

    @contextlib.contextmanager
    def toxic(self, kind: str, /, *, stream: str = "downstream", **attributes: int) -> Generator[None]:
        """Add a toxic of Toxiproxy, such as latency or reset_peer, until the block ends."""
        name = f"{kind}-{uuid.uuid4().hex}"
        body = {"name": name, "type": kind, "stream": stream, "attributes": attributes}
        self._api.post(f"/proxies/{self._name}/toxics", json=body).raise_for_status()

        try:
            yield
        finally:
            self._api.delete(f"/proxies/{self._name}/toxics/{name}").raise_for_status()


@final
class Toxiproxy:
    """A running Toxiproxy, on the network of the host, so a proxy reaches a published port of a server."""

    __slots__ = ("_api",)

    def __init__(self, api: httpx.Client) -> None:
        self._api = api

    @contextlib.contextmanager
    def proxy(self, upstream: tuple[str, int]) -> Generator[Proxy]:
        """A proxy to upstream, removed when the block ends."""
        name = uuid.uuid4().hex
        body = {"name": name, "listen": "127.0.0.1:0", "upstream": f"{upstream[0]}:{upstream[1]}"}
        created = self._api.post("/proxies", json=body)
        created.raise_for_status()
        host, _, port = created.json()["listen"].rpartition(":")

        try:
            yield Proxy(self._api, name, (host, int(port)))
        finally:
            self._api.delete(f"/proxies/{name}").raise_for_status()


@contextlib.contextmanager
def running_toxiproxy() -> Generator[Toxiproxy]:
    """Run Toxiproxy until the block ends, its API on a free port: each process of xdist runs its own."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    container = DockerContainer(_IMAGE).with_kwargs(network_mode="host").with_command(f"-host=127.0.0.1 -port={port}")

    with container, httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5) as api:
        deadline = time.monotonic() + 30
        while True:
            try:
                api.get("/version").raise_for_status()
                break
            except httpx.TransportError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.1)
        yield Toxiproxy(api)
