from pashe.errors import InvalidOptionsError
from pashe.options import NotFound

try:
    NotFound(on=LookupError)  # works: NotFound(ttl=30, on=LookupError)
except InvalidOptionsError as error:
    assert "NotFound.ttl is 0" in str(error)
