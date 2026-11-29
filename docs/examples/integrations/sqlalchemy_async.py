# --8<-- [start:show]
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import StaticPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from pashe import AsyncCache
from pashe.backends import AsyncMemoryBackend
from pashe.contrib.sqlalchemy import after_commit


class Base(DeclarativeBase): ...


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]


# yours: create_async_engine("postgresql+asyncpg://..."); the example keeps one database in memory
engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
SessionLocal = async_sessionmaker(engine)
cache = AsyncCache(AsyncMemoryBackend())
app = FastAPI()


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal.begin() as session:  # commits after the route, for every route
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


@cache(ttl=60, key="user:{user_id}", tags=["user:{user_id}"])
async def get_user_name(user_id: int) -> str:
    async with SessionLocal() as session:
        return (await session.get_one(User, user_id)).name


async def rename(session: AsyncSession, user_id: int, name: str) -> None:
    (await session.get_one(User, user_id)).name = name
    after_commit(session, cache.invalidate_tags, f"user:{user_id}")  # awaited within the commit of get_session


@app.get("/users/{user_id}")
async def read_user(user_id: int) -> str:
    return await get_user_name(user_id)


@app.put("/users/{user_id}")
async def rename_user(user_id: int, name: str, session: SessionDep) -> None:
    await rename(session, user_id, name)


# --8<-- [end:show]
async def add_user() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with SessionLocal.begin() as session:
        session.add(User(id=1, name="Ada"))
