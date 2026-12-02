from pashe import Cache
from pashe.backends import MemoryBackend
from pashe.errors import NotFoundError
from pashe.options import NotFound

cache = Cache(MemoryBackend())


@cache(ttl=60, key="user:{user_id}", not_found=NotFound(ttl=30, on=LookupError))
def get_user(user_id: int) -> str:
    raise LookupError(user_id)


try:
    get_user(7)
except NotFoundError as error:
    assert "was not found" in str(error)
