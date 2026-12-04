"""What a call is stored under: the key of its entry and the tags it carries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class EntryKey:
    key: str  # without the prefix of the cache
    tags: tuple[str, ...]
    stored_key: str  # with the prefix, as the backend stores it
