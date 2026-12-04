"""What the errors of Postgres mean, by their SQLSTATE: the same for every library."""

from __future__ import annotations

from typing import Final

from pashe.errors import BackendError, EntryTooLargeError, PasheError

# A connection lost or refused for now, no resources, a timeout or a cancel, a shutdown, an error of the
# system, and a deadlock or a serialization failure: the same call may work later.
_OUTAGES: Final = ("08", "40", "53", "55", "57", "58")
_READ_ONLY: Final = "25006"  # a replica a failover left behind
_TOO_LARGE: Final = "54000"  # a value past 1 GB, or a key past what an index takes
_OUT_OF_RANGE: Final = "22003"
_NO_TABLE: Final = "42P01"


def translated(error: Exception, sqlstate: str | None) -> PasheError | OverflowError | None:
    """The error of pashe that error stands for; None for one that shows a bug, which goes up as it is."""
    if sqlstate is None or sqlstate.startswith(_OUTAGES) or sqlstate == _READ_ONLY:
        return BackendError(f"postgres: {error}")
    if sqlstate == _TOO_LARGE:
        return EntryTooLargeError(None, None)
    if sqlstate == _OUT_OF_RANGE:
        return OverflowError("postgres: the result is out of the signed 64-bit range of a counter")
    if sqlstate == _NO_TABLE:
        error.add_note(
            "pashe: create it with create_table of the backend, when the application starts or in a migration"
        )
    return None
