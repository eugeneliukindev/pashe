from pashe.errors import InvalidOptionsError
from pashe.options import Negative

try:
    Negative(on=LookupError)  # works: Negative(ttl=30, on=LookupError)
except InvalidOptionsError as error:
    assert "Negative.ttl is 0" in str(error)
