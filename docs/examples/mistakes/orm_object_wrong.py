# region a database with SQLAlchemy
import sqlalchemy
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.codecs import PickleCodec


engine = sqlalchemy.create_engine("sqlite://")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    orders: Mapped[list["Order"]] = relationship()


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(sqlalchemy.ForeignKey("users.id"))


Base.metadata.create_all(engine)
with Session(engine) as session:
    session.add(User(id=1, name="Ada", orders=[Order(id=1)]))
    session.commit()
# endregion

cache = Cache(MemoryBackend(), codec=PickleCodec(secret="a secret of 32 bytes or more...."))


@cache(ttl=60, key="user:{user_id}")
def get_user(user_id: int) -> User:  # an object of the session
    with Session(engine) as session:
        return session.get(User, user_id)
