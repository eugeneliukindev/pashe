# region imports
from pashe import Cache
from pashe.backends import SQLiteBackend

# endregion

cache = Cache(SQLiteBackend("cache.db"))  # every process of this machine
login_codes = cache.values("login_codes", str, ttl=600)


def send_code(email: str) -> None:
    login_codes.set(email, "482913")  # one process sends the mail


def check_code(email: str, entered: str) -> bool:
    code = login_codes.get(email)  # another process checks: None once it expired
    if code != entered:
        return False
    return login_codes.delete(email)  # of two checks at once, one deletes it
