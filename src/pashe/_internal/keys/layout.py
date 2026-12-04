"""How the keys of the cache's own are told from yours: what they start with, in every backend."""

from __future__ import annotations

import enum
from typing import TYPE_CHECKING, Final, final

from pashe._internal.checks import validate_item_types, validate_type
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from pashe.options import Tags

OWN: Final = "__"  # what every KeyPrefix and OwnTag starts with, and no key or tag of yours may


@final
@enum.unique
class KeyPrefix(enum.StrEnum):
    # The values are the format of keys in backends: after the release they do not change.
    TAG = "__tag:"
    LOAD_LOCK = "__load_lock:"
    REFRESH_LOCK = "__refresh_lock:"
    LOCK = "__lock:"
    LOCK_SLOT = "__lock_slot:"
    LOCK_FENCE = "__lock_fence:"
    SLIDING_WINDOW = "__rate_limit:sliding:"
    FIXED_WINDOW = "__rate_limit:fixed:"
    TOKEN_BUCKET = "__rate_limit:bucket:"  # noqa: S105 - a start of keys, no secret


@final
@enum.unique
class OwnTag(enum.StrEnum):
    # Every entry carries them, so invalidate_all is one more version and no scan. The values are the format of keys
    # in backends, as in KeyPrefix.
    ALL = "__all"
    FUNCTION = "__function:"


def parse_entry_key(key: str) -> str:
    """A key of yours, as you give it: a str, not one of the keys of the cache's own."""
    validate_type("key", key, str)

    if key.startswith(OWN):
        msg = f"key {key!r} starts with {OWN!r}, which the keys of the cache's own start with"
        raise InvalidOptionsError(msg)
    return key


def parse_entry_tags(tags: Tags) -> tuple[str, ...]:
    """Tags of yours, or their templates: a list or a tuple of str, none like a tag of pashe's own."""
    validate_type("tags", tags, list | tuple)  # pyrefly: ignore[implicit-any-type-argument]  # the classes isinstance takes, not a type to parameterize
    validate_item_types("tags", tags, str)

    own = next((tag for tag in tags if tag.startswith(OWN)), None)
    if own is not None:
        msg = f"tag {own!r} starts with {OWN!r}, which the tags of pashe itself start with"
        raise InvalidOptionsError(msg)
    return tuple(tags)
