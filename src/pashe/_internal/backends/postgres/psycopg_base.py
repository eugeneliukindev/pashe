from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

import psycopg

from pashe._internal.backends.postgres.errors import translated

if TYPE_CHECKING:
    from collections.abc import Generator


@contextlib.contextmanager
def translated_errors() -> Generator[None]:
    """The errors of psycopg raised as those of pashe; an async call awaits in it as a sync one does."""
    try:
        yield
    except psycopg.Error as error:
        # an OperationalError with no SQLSTATE is of the library: no connection, or none in the pool
        if error.sqlstate is None and not isinstance(error, psycopg.OperationalError):
            raise

        own = translated(error, error.sqlstate)
        if own is None:
            raise
        raise own from error
