"""A callback after the commit of a SQLAlchemy session."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from pashe import AsyncCache, Cache
from pashe.backends import AsyncMemoryBackend, MemoryBackend
from pashe.contrib.sqlalchemy import after_commit
from tests.harness.helpers import FailingMemoryBackend

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from pashe import CachedFunction


@pytest.fixture
def sessions() -> Iterator[sessionmaker[Session]]:
    engine = create_engine("sqlite://")
    _Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        session.add_all([_User(id=1, name="Ada"), _User(id=2, name="Grace")])

    yield sessionmaker(engine)

    engine.dispose()


def test_a_callback_runs_once_its_transaction_commits(sessions: sessionmaker[Session]) -> None:
    cache = Cache(MemoryBackend())
    get_name, loads = _cached_names(cache, sessions)
    get_name(1)

    with sessions.begin() as session:
        _rename(session, cache, 1, "Lovelace")
        session.flush()
        inside = get_name(1)
    after = get_name(1)

    assert (inside, after) == ("Ada", "Lovelace")
    assert loads == [1, 1]


def test_a_rollback_runs_nothing(sessions: sessionmaker[Session]) -> None:
    cache = Cache(MemoryBackend())
    get_name, loads = _cached_names(cache, sessions)
    get_name(1)

    with sessions() as session:
        _rename(session, cache, 1, "Lovelace")
        session.rollback()
        session.commit()
    get_name(1)

    assert loads == [1]


def test_a_savepoint_runs_with_its_outermost_commit_or_not_at_all(sessions: sessionmaker[Session]) -> None:
    cache = Cache(MemoryBackend())
    get_name, loads = _cached_names(cache, sessions)
    get_name(1)
    get_name(2)

    with sessions.begin() as session:
        with session.begin_nested():
            _rename(session, cache, 1, "Lovelace")
        released = get_name(1)
        savepoint = session.begin_nested()
        _rename(session, cache, 2, "Hopper")
        session.flush()
        savepoint.rollback()
    names = (get_name(1), get_name(2))

    assert (released, names) == ("Ada", ("Lovelace", "Grace"))
    assert loads == [1, 2, 1]


def test_an_error_of_the_backend_after_a_commit_is_logged(
    sessions: sessionmaker[Session],
    caplog: pytest.LogCaptureFixture,
) -> None:
    backend = FailingMemoryBackend()
    cache = Cache(backend)
    backend.down = True

    with caplog.at_level(logging.ERROR, logger="pashe"), sessions.begin() as session:
        _rename(session, cache, 1, "Lovelace")

    assert "failed after a commit" in caplog.text
    with sessions() as session:
        assert session.get_one(_User, 1).name == "Lovelace"


def test_a_callback_that_raises_leaves_the_others_their_turn(sessions: sessionmaker[Session]) -> None:
    ran: list[str] = []

    def fail() -> None:
        msg = "a bug of the callback"
        raise ZeroDivisionError(msg)

    with sessions() as session:
        session.get_one(_User, 1).name = "Lovelace"
        after_commit(session, fail)
        after_commit(session, ran.append, "after")

        with pytest.raises(ZeroDivisionError, match="a bug of the callback"):
            session.commit()

    assert ran == ["after"]


def test_a_session_in_no_transaction_is_refused(sessions: sessionmaker[Session]) -> None:
    with sessions() as session, pytest.raises(RuntimeError, match="no transaction"):
        after_commit(session, print)


# An AsyncSession and an AsyncCache


@pytest.fixture
async def async_sessions() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as connection:
        await connection.run_sync(_Base.metadata.create_all)
    makes = async_sessionmaker(engine)
    async with makes.begin() as session:
        session.add(_User(id=1, name="Ada"))

    yield makes

    await engine.dispose()


async def test_an_async_session_awaits_an_async_callback(
    async_sessions: async_sessionmaker[AsyncSession],
) -> None:
    cache = AsyncCache(AsyncMemoryBackend())
    loads: list[int] = []

    @cache(ttl=60, key="user:{user_id}", tags=["user:{user_id}"])
    async def get_name(user_id: int) -> str:
        loads.append(user_id)
        async with async_sessions() as session:
            return (await session.get_one(_User, user_id)).name

    await get_name(1)
    async with async_sessions.begin() as session:
        (await session.get_one(_User, 1)).name = "Lovelace"
        after_commit(session, cache.invalidate_tags, "user:1")
    renamed = await get_name(1)

    assert renamed == "Lovelace"
    assert loads == [1, 1]


class _Base(DeclarativeBase): ...


class _User(_Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]


def _cached_names(cache: Cache, sessions: sessionmaker[Session]) -> tuple[CachedFunction[[int], str], list[int]]:
    loads: list[int] = []

    @cache(ttl=60, key="user:{user_id}", tags=["user:{user_id}"])
    def get_name(user_id: int) -> str:
        loads.append(user_id)
        with sessions() as session:
            return session.get_one(_User, user_id).name

    return get_name, loads


def _rename(session: Session, cache: Cache, user_id: int, name: str) -> None:
    session.get_one(_User, user_id).name = name
    after_commit(session, cache.invalidate_tags, f"user:{user_id}")
