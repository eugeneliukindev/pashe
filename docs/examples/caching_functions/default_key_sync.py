# ruff: noqa: ARG001 - a parameter there makes the key, as the page shows
# --8<-- [start:setup]
import enum
from datetime import date
from typing import TypedDict

from pashe import Cache
from pashe.backends import MemoryBackend


class User(TypedDict):
    id: int


class Page(TypedDict):
    id: int


class Report(TypedDict):
    id: int


class Price(TypedDict):
    cents: int


class Plan(enum.Enum):
    FREE = "free"


# --8<-- [end:setup]
__name__ = "app.users"  # the module of the page, so the keys read as it says
# --8<-- [start:show]
cache = Cache(MemoryBackend(), prefix="shop:")  # every key starts with the prefix


@cache(ttl=60)
def get_user(user_id: int) -> User:
    return User(id=user_id)  # your query to the database


get_user(1)  # shop:app.users.get_user:user_id=1
get_user(user_id=1)  # shop:app.users.get_user:user_id=1


@cache(ttl=60)
def get_page(team_id: int, lang: str = "ru") -> Page:
    return Page(id=team_id)


get_page(1)  # shop:app.users.get_page:team_id=1:lang='ru'
get_page(1, "en")  # shop:app.users.get_page:team_id=1:lang='en'


class Users:
    @cache(ttl=60)
    def get(self, user_id: int) -> User:
        return User(id=user_id)


Users().get(1)  # shop:app.users.Users.get:user_id=1


@cache(ttl=60)
def report(day: date, plan: Plan) -> Report:
    return Report(id=day.toordinal())


report(date(2026, 1, 2), Plan.FREE)  # shop:app.users.report:day=datetime.date(2026, 1, 2):plan=Plan.FREE
# --8<-- [end:show]
