"""What a call is stored under: the key of its entry and the tags it carries.

A cached function, a batch and values make it; the storage reads it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class EntryKey:
    key: str  # as the cache gives it to its backend, which puts the prefix of the cache in front
    tags: tuple[str, ...]
    stored_key: str  # as the backend stores it, with the prefix: what a hook, an error and the cipher name
