# --8<-- [start:show]
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import StaticPool, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.contrib.sqlalchemy import after_commit


class Base(DeclarativeBase): ...


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]


# yours: create_engine("postgresql+psycopg://..."); the example keeps one database in memory
engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(engine)
cache = Cache(MemoryBackend())
app = FastAPI()


def get_session() -> Iterator[Session]:
    with SessionLocal.begin() as session:  # commits after the route, for every route
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


@cache(ttl=60, key="user:{user_id}", tags=["user:{user_id}"])
def get_user_name(user_id: int) -> str:
    with SessionLocal() as session:
        return session.get_one(User, user_id).name


def rename(session: Session, user_id: int, name: str) -> None:
    session.get_one(User, user_id).name = name
    after_commit(session, cache.invalidate_tags, f"user:{user_id}")  # not now: get_session commits later


@app.get("/users/{user_id}")
def read_user(user_id: int) -> str:
    return get_user_name(user_id)


@app.put("/users/{user_id}")
def rename_user(user_id: int, name: str, session: SessionDep) -> None:
    rename(session, user_id, name)


# --8<-- [end:show]
def add_user() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal.begin() as session:
        session.add(User(id=1, name="Ada"))
