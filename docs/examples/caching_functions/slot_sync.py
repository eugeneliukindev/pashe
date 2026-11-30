from pashe import Cache
from pashe.backends import MemoryBackend

cache = Cache(MemoryBackend())


@cache.slot(ttl=600, key="otp:{email}")
def login_code(email: str) -> str:
    raise NotImplementedError  # never runs: the signature finds the value, the annotation types it


def send_code(email: str) -> None:
    login_code.set("482913", email)  # one process sends the mail


def check_code(
    email: str,
    entered: str,
) -> bool:
    code = login_code.get(email)  # another process checks: None once it expired
    if code != entered:
        return False
    login_code.delete(email)  # a one-time code
    return True


def main() -> None:
    send_code("ada@example.com")
    assert check_code("ada@example.com", "482913")
    assert not check_code("ada@example.com", "482913")  # a code works once
