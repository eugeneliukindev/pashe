"""The integers incr stores in every backend: signed 64-bit, as ASCII decimal, as Redis stores them."""

from __future__ import annotations

import re
from typing import Final

from pashe.errors import EntryTypeError

_INT64_MIN: Final = -0x8000000000000000
_INT64_MAX: Final = 0x7FFFFFFFFFFFFFFF
_DECIMAL: Final = re.compile(rb"0|-?[1-9][0-9]*")  # a counter as Redis takes it: no leading 0, no -0


def validate_int64(name: str, value: int) -> None:
    """The counters of every backend are signed 64-bit integers, as Redis stores them."""
    if not _INT64_MIN <= value <= _INT64_MAX:
        msg = f"{name} is {value}: out of the signed 64-bit range of a counter"
        raise OverflowError(msg)


def parse_counter(where: str, data: bytes) -> int:
    """The integer incr stores, as ASCII decimal: any other value is not a counter; where names what stored it."""
    if _DECIMAL.fullmatch(data) is None:
        msg = f"{where}: value is not an integer"
        raise EntryTypeError(msg)

    parsed = int(data)
    try:
        validate_int64(f"{where}.value", parsed)
    except OverflowError as error:
        raise EntryTypeError(str(error)) from error
    return parsed
