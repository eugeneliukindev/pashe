"""A server of the tests in Docker, which knows how it starts; it knows nothing of pytest."""

from __future__ import annotations

import contextlib
import dataclasses
import enum
import socket
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, NamedTuple

from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import ExecWaitStrategy

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping

    import redis

_SLOTS: Final = 16384
_JOIN_SECONDS: Final = 60


class Feature(enum.Enum):
    """What some servers lack."""

    SHARDED_PUBSUB = "sharded pub/sub"
    OVERFLOW_ERROR = "an error of its own for an increment past 2^63"


class Address(NamedTuple):
    host: str
    port: int


@dataclass(frozen=True, slots=True)
class Endpoint:
    """Where the host of Docker reaches a running server, on any system: at a published port."""

    address: Address
    # by the address of each node inside Docker, which the nodes announce
    published: Mapping[Address, Address]

    @property
    def url(self) -> str:
        return f"redis://{self.address.host}:{self.address.port}"

    def remap(self, address: tuple[str, int]) -> tuple[str, int]:
        """The address_remap of a RedisCluster: where the host reaches the node that announces address."""
        return self.published.get(Address(*address), address)


@dataclass(frozen=True, slots=True)
class Server:
    """One container: image, run with command, or with the one of the image when empty.

    It has started once ready, a command run inside, succeeds: Docker takes connections to a
    published port before the server does, and KeyDB takes them two seconds before it answers.
    """

    image: str
    port: int
    command: str = ""
    ready: str = "redis-cli -p {port} ping | grep -q PONG"
    lacks: frozenset[Feature] = frozenset()
    environment: Mapping[str, str] = dataclasses.field(default_factory=dict[str, str])

    @contextlib.contextmanager
    def running(self) -> Generator[Endpoint]:
        """Run it until the block ends."""
        container = (
            DockerContainer(self.image)
            .with_command(self.command)
            .with_exposed_ports(self.port)
            .with_tmpfs_mount("/data")
            .waiting_for(ExecWaitStrategy(["sh", "-c", self.ready.format(port=self.port)]))
        )
        for name, value in self.environment.items():
            container.with_env(name, value)
        with container:
            inside = Address(container.get_docker_client().bridge_ip(container.get_container_id()), self.port)
            # an IP: redis-py looks localhost up for each node of a cluster, which blocks the event loop
            host = socket.gethostbyname(container.get_container_host_ip())
            outside = Address(host, container.get_exposed_port(self.port))
            yield Endpoint(outside, {inside: outside})


@dataclass(frozen=True, slots=True)
class Cluster:
    """Three containers of node, joined by the protocol of the cluster, so no tool of the image is needed."""

    node: Server

    @property
    def lacks(self) -> frozenset[Feature]:
        return self.node.lacks

    @contextlib.contextmanager
    def running(self) -> Generator[Endpoint]:
        """Run it until the block ends, once every node serves every slot."""
        import redis  # noqa: PLC0415 - nox reads the catalog without the extras, which bring redis-py

        with self.node.running() as first, self.node.running() as second, self.node.running() as third:
            published = {**first.published, **second.published, **third.published}
            with contextlib.ExitStack() as clients:
                nodes = [
                    clients.enter_context(redis.Redis(*outside, socket_timeout=5)) for outside in published.values()
                ]
                _join(nodes, list(published))
            yield Endpoint(first.address, published)


def _join(nodes: list[redis.Redis], inside: list[Address]) -> None:
    for index, node in enumerate(nodes):
        # one run of slots each: scattered ones make a reply to CLUSTER SLOTS that redis-py parses for a second
        mine = range(index * _SLOTS // len(nodes), (index + 1) * _SLOTS // len(nodes))
        node.execute_command("CLUSTER ADDSLOTS", *mine)  # type: ignore[no-untyped-call]
        node.execute_command("CLUSTER SET-CONFIG-EPOCH", index + 1)  # type: ignore[no-untyped-call]
    for address in inside[1:]:
        nodes[0].execute_command("CLUSTER MEET", *address)  # type: ignore[no-untyped-call]

    deadline = time.monotonic() + _JOIN_SECONDS
    while not all(_serves(node, len(nodes)) for node in nodes):
        if time.monotonic() > deadline:
            msg = f"the nodes are not one cluster after {_JOIN_SECONDS} s"
            raise TimeoutError(msg)
        time.sleep(0.05)


def _serves(node: redis.Redis, size: int) -> bool:
    info: Any = node.execute_command("CLUSTER INFO")  # type: ignore[no-untyped-call]
    return bool(info["cluster_state"] == "ok" and info["cluster_size"] == str(size))
