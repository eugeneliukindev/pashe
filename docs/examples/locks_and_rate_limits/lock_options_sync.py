# --8<-- [start:show]
import tempfile
from pathlib import Path

from pashe import Locks
from pashe.backends import SQLiteBackend

backend = SQLiteBackend(Path(tempfile.gettempdir()) / "my-app-cache.db")  # every process of the machine
locks = Locks(backend)


@locks.locked(
    ttl=30,  # the lock lives this long unextended
    key="report:{report_id}",  # a template; None: one per function
    timeout=None,  # the longest wait; None: forever
    max_holders=1,  # how many hold it at once
)
def build(report_id: int) -> None: ...


def main() -> None:
    with locks.lock(
        "nightly-export",  # the name of the lock
        ttl=30,  # as in locked
        timeout=10,  # as in locked
        max_holders=1,  # as in locked
    ):
        build(1)

    lock = locks.try_lock(
        "nightly-export",  # the name of the lock
        ttl=30,  # as in locked; no wait, no timeout
        max_holders=1,  # as in locked
    )
    if lock is not None:  # None: it is taken
        with lock:
            build(1)


# --8<-- [end:show]
