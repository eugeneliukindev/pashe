import warnings

from pashe import Locks
from pashe.backends import MemoryBackend
from pashe.errors import OneProcessWarning

warnings.simplefilter("error")

try:
    Locks(MemoryBackend())  # works without a warning: Locks(SQLiteBackend("cache.db"))
except OneProcessWarning as error:
    assert "use a shared backend" in str(error)
