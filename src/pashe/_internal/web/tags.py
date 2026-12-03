"""What a tag must be for a CDN: the tag header that names it and the purge that drops it take one rule."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from pashe._internal.checks import validate_item_types
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Sequence

TAG_BYTES: Final = 1024  # the longest tag Cloudflare and Fastly purge
HEADER_BYTES: Final = 16_000  # Fastly drops the keys of a Surrogate-Key past 16 KB, with no error


def is_plain_tag(tag: str, *, separator: str) -> bool:
    """Whether a CDN reads tag as one tag: printable ASCII, with no space and no separator of its header."""
    plain = tag.isascii() and tag.isprintable() and " " not in tag and separator not in tag
    return bool(tag) and plain and len(tag) <= TAG_BYTES


def parse_purge_tags(tags: Sequence[str], *, separator: str) -> list[str]:
    """Tags a CDN can be asked for, each once: one it would read as another, or as two, is refused."""
    validate_item_types("tags", tags, str)
    for tag in tags:
        if not is_plain_tag(tag, separator=separator):
            msg = (
                f"tag {tag!r} cannot be purged: 1 to {TAG_BYTES} printable ASCII characters, no space, no {separator!r}"
            )
            raise InvalidOptionsError(msg)

    return list(dict.fromkeys(tags))
