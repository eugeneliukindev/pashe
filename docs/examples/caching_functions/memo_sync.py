# --8<-- [start:show]
from typing import TypedDict

import pashe
from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())


class User(TypedDict):
    id: int
    name: str


@cache(ttl=60, key="user:{user_id}")
def get_user(user_id: int) -> User:
    return User(id=user_id, name="Ada")  # your database


def can_edit(user_id: int) -> bool:
    return (get_user(user_id))["name"] == "Ada"  # reads the user again


def show_profile(user_id: int) -> str:
    with pashe.memo():  # around one request
        user = get_user(user_id)  # reads the backend
        editable = can_edit(user_id)  # the same key: from memory
    return f"{user['name']}, editable: {editable}"


# --8<-- [end:show]
def main() -> None:
    show_profile(1)
