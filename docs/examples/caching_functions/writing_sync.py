from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.options import Invalidation, Stale

cache = Cache(MemoryBackend())
names = {1: "Ann", 2: "Bob"}  # your database


@cache(ttl=60, key="user:{user_id}", tags=["users"], stale=Stale(while_revalidate=30))
def get_name(user_id: int) -> str:
    return names[user_id]


def main() -> None:
    assert get_name.get(1) is None  # nothing stored yet, and get loads nothing
    assert get_name(1) == "Ann"  # loaded and stored

    get_name.set("Ada", 1)  # you know the new result: it replaces the stored one
    assert get_name(1) == "Ada"

    assert get_name.refresh(1) == "Ann"  # loaded now, and stored

    assert get_name.delete(1)  # one result: its entry is removed, True if there was one
    assert get_name.get(1) is None

    get_name(1)
    names[1] = "Grace"
    cache.invalidate_tags("users", invalidation=Invalidation.SOFT)  # old, and still answers
    assert get_name(1) == "Ann"  # at once; a refresh runs in the background

    cache.invalidate_tags("users")  # old, and answers no more
    assert get_name(1) == "Grace"  # loaded
