from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())

login_codes = cache.values("login_codes", str, ttl=600)


def send_code(email: str) -> None:
    login_codes.set(email, "482913")  # one process sends the mail


def check_code(
    email: str,
    entered: str,
) -> bool:
    code = login_codes.get(email)  # another process checks: None once it expired
    if code != entered:
        return False
    return login_codes.delete(email)  # of two checks at once, one deletes it


def main() -> None:
    send_code("ada@example.com")
    assert check_code("ada@example.com", "482913")
    assert not check_code("ada@example.com", "482913")  # a code works once
