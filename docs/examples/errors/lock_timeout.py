from pashe import Locks
from pashe.backends import SQLiteBackend
from pashe.errors import LockTimeoutError

locks = Locks(SQLiteBackend("cache.db"))
held = locks.try_lock("report", ttl=30)

try:
    with held, locks.lock("report", ttl=30, timeout=0.1):
        pass
except LockTimeoutError as error:
    assert "report" in str(error)
