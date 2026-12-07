"""The locks that Locks and AsyncLocks of pashe give: held in the backend, for every process over it.

What you make once stands in pashe itself, as Locks; what you get from it stands here.
"""

__all__ = ["AsyncLock", "Lock"]

from pashe._internal.locks.lock_async import AsyncLock
from pashe._internal.locks.lock_sync import Lock
