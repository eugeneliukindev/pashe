from __future__ import annotations

from typing import TYPE_CHECKING

from pashe._internal.checks import validate_item_types
from pashe.errors import InvalidOptionsError

if TYPE_CHECKING:
    from collections.abc import Sequence


def parse_purge_tags(tags: Sequence[str], *, separator: str, max_bytes: int) -> list[str]:
    """Tags a CDN can be asked for, each once: one it would read as another, or as two, is refused."""
    validate_item_types("tags", tags, str)
    for tag in tags:
        plain = tag.isascii() and tag.isprintable() and " " not in tag and separator not in tag
        if not tag or not plain or len(tag) > max_bytes:
            msg = (
                f"tag {tag!r} cannot be purged: 1 to {max_bytes} printable ASCII characters, no space, no {separator!r}"
            )
            raise InvalidOptionsError(msg)
    return list(dict.fromkeys(tags))
