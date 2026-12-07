"""SQLAlchemy: a callback after the commit of a session, such as an invalidation; the sqlalchemy extra.

Name the tags where the function writes, and invalidate them once its caller commits::

    def get_session() -> Iterator[Session]:  # a dependency of FastAPI: commits after the route
        with SessionLocal.begin() as session:
            yield session


    def rename(session: Session, user_id: int, name: str) -> None:
        session.get_one(User, user_id).name = name
        after_commit(session, cache.invalidate_tags, f"user:{user_id}")
"""

from __future__ import annotations

__all__ = ["after_commit"]

import inspect
import logging
from typing import TYPE_CHECKING, Final, final

from pashe.errors import BackendError, MissingExtraError

try:  # noqa: WPS229 - the imports of one extra fail together
    from sqlalchemy import event
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.util import await_only  # await_ from 2.1 on; this name works on 2.0 too
except ModuleNotFoundError as error:
    raise MissingExtraError(__name__, "sqlalchemy", name=error.name) from error

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.orm import Session, SessionTransaction

_logger: Final = logging.getLogger("pashe")

type _Callback = Callable[[], object]

_PENDING: Final = "pashe.after_commit"


def after_commit[*Ts](
    session: Session | AsyncSession,
    callback: Callable[[*Ts], object],  # noqa: WPS356 - *Ts unpacks the types of args
    /,
    *args: *Ts,  # noqa: WPS356
) -> None:
    """Run callback(*args) after the commit of the transaction session runs in now.

    It runs after the commit of the outermost transaction, not after a savepoint is released, and
    not at all after a rollback, a rollback of a savepoint included. An awaitable it returns, as
    AsyncCache.invalidate_tags does, is awaited within the commit of an AsyncSession. A BackendError
    of it is logged to the logger ``pashe``: the commit is done, and a cached result stays until
    its TTL ends; another error raises from the commit, after the commit and every other callback, in an
    ExceptionGroup when several fail.

    Args:
        session: a Session or an AsyncSession, within its transaction: after a write, which begins it.
        callback: what to run, such as ``cache.invalidate_tags``.
        *args: the arguments of callback, such as the tags.

    Raises:
        RuntimeError: the session runs in no transaction, so there is no commit to wait for.

    Examples:
        The function that writes names the tags, and its caller commits, such as a dependency
        of FastAPI that opens the session for every route:

        >>> from pashe import Cache
        >>> from pashe.backends import MemoryBackend
        >>> from pashe.contrib.sqlalchemy import after_commit
        >>> from sqlalchemy import create_engine, text
        >>> from sqlalchemy.orm import Session
        >>> cache = Cache(MemoryBackend())
        >>> engine = create_engine("sqlite://")
        >>> with engine.begin() as connection:
        ...     _ = connection.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)"))
        >>> def rename(session: Session, user_id: int, name: str) -> None:
        ...     session.execute(text("UPDATE users SET name = :name WHERE id = :id"), {"name": name, "id": user_id})
        ...     after_commit(session, cache.invalidate_tags, f"user:{user_id}")
        >>> with Session(engine) as session, session.begin():  # commits at the end of the block
        ...     rename(session, 1, "Grace")
        >>> engine.dispose()
    """
    sync_session = session.sync_session if isinstance(session, AsyncSession) else session
    transaction = sync_session.get_nested_transaction() or sync_session.get_transaction()
    if transaction is None:
        msg = "the session runs in no transaction: call after_commit after a write of the session"
        raise RuntimeError(msg)

    pending = sync_session.info.get(_PENDING)
    if pending is None:
        pending = _Pending()
        sync_session.info[_PENDING] = pending
        event.listen(sync_session, "after_commit", pending.after_commit)
        event.listen(sync_session, "after_transaction_end", pending.after_transaction_end)

    pending.add(transaction, lambda: callback(*args))


@final
class _Pending:
    # The callbacks each transaction of a session collects: a savepoint gives its own to its parent when
    # it is released and drops them when it rolls back; the outermost runs them when it commits.
    __slots__ = ("_callbacks", "_committed")

    def __init__(self) -> None:
        self._callbacks: dict[SessionTransaction, list[_Callback]] = {}
        self._committed: set[SessionTransaction] = set()

    def add(self, transaction: SessionTransaction, callback: _Callback) -> None:
        self._callbacks.setdefault(transaction, []).append(callback)

    def after_commit(self, session: Session) -> None:
        """Fired for a savepoint released too: after_transaction_end decides by the transaction."""
        transaction = session.get_nested_transaction() or session.get_transaction()
        if transaction is not None and transaction in self._callbacks:
            self._committed.add(transaction)

    def after_transaction_end(self, session: Session, transaction: SessionTransaction) -> None:  # noqa: ARG002 - SQLAlchemy passes it
        callbacks = self._callbacks.pop(transaction, [])
        committed = transaction in self._committed
        self._committed.discard(transaction)
        if not committed:
            return

        # a savepoint released: its parent may still roll back
        if transaction.parent is not None:
            self._callbacks.setdefault(transaction.parent, []).extend(callbacks)
            return

        _run_callbacks(callbacks)


def _run_callbacks(callbacks: list[_Callback]) -> None:  # noqa: WPS231 - every callback, and what each of its errors means
    """Run every callback: one that fails leaves the others their turn, as each covers a write of its own."""
    failed: list[Exception] = []
    for callback in callbacks:
        try:
            result = callback()
            if inspect.isawaitable(result):
                # within the greenlet of AsyncSession.commit
                await_only(result)
        except BackendError:
            _logger.exception("pashe: a callback failed after a commit: what it would change stays as it was")
        except Exception as error:  # noqa: BLE001 - not dropped: raised once every callback ran
            failed.append(error)

    if len(failed) == 1:
        raise failed[0]
    if failed:
        msg = "callbacks failed after a commit"
        raise ExceptionGroup(msg, failed)
